import re
import time
import unicodedata
from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

from pydantic import TypeAdapter, ValidationError

from backend.models.assistant import (
    ActionPreview, AssistantAnswer, AssistantTurn, ExpenseProposal, ExtractedIntent,
    Intent, ProfileProposal, Proposal,
)
from backend.models.farm import ExpenseInput, FarmProfile
from backend.services.farm_records import FarmRecords, MissingRecord, RecordConflict
from backend.services.agriculture_sources import SOURCES
from backend.services.profitability import calculate_comparison

ACTION_TTL = 15 * 60
PROPOSAL_ADAPTER = TypeAdapter(Proposal)
INDIA_TIME = timezone(timedelta(hours=5, minutes=30))
AMOUNT_PATTERN = r"[0-9]{1,9}(?:\.[0-9]{1,2})?"
NUMBER_MENTION = r"(?<![\d.,])\d+(?:,\d+)*(?:\.\d+)?(?!\d|[.,]\d)"
UNCERTAIN = re.compile(
    r"లేదా|మధ్య|నుంచి|నుండి|వరకు|సుమారు|దాదాపు|అటు ఇటు|"
    r"\b(?:or|to|about|around|roughly|between|approximately)\b|\d\s*[-–/]\s*\d", re.I,
)
TELUGU_DIGITS = {
    "ఒక": 1, "ఒక్క": 1, "ఒకటి": 1, "రెండు": 2, "మూడు": 3, "నాలుగు": 4,
    "ఐదు": 5, "ఆరు": 6, "ఏడు": 7, "ఎనిమిది": 8, "తొమ్మిది": 9, "పది": 10,
}
CROP_ALIASES = [
    {"rice", "paddy", "వరి", "vari"},
    {"groundnut", "peanut", "వేరుశనగ", "వేరుశెనగ", "వేరుసెనగ", "పల్లీలు"},
    {"redgram", "pigeonpea", "కంది", "కందులు"},
    {"millet", "millets", "చిరుధాన్యాలు"},
    {"maize", "corn", "మొక్కజొన్న"},
    {"cotton", "పత్తి"},
]
CATEGORIES_TE = {
    "seeds": "విత్తనాలు", "fertilizer": "ఎరువులు", "labour": "కూలీలు",
    "irrigation": "నీటిపారుదల", "equipment": "పరికరాలు", "transport": "రవాణా",
    "harvesting": "కోత", "other": "ఇతర",
}
EXPENSE_TERMS = {
    "seeds": r"\bseeds?\b|విత్తన",
    "fertilizer": r"\bfertili[sz]ers?\b|ఎరువ",
    "labour": r"\blabou?r\b|కూలీ|కూలి|కూలీల",
    "irrigation": r"\birrigation\b|నీటిపారుదల|సాగునీటి",
    "equipment": r"\bequipment\b|పరికర",
    "transport": r"\btransport\b|రవాణా",
    "harvesting": r"\bharvest(?:ing)?\b|కోత",
}
CURRENCY_TOKEN = re.compile(
    rf"(?:₹|\brs\.?)\s*(?P<prefixed>{NUMBER_MENTION})"
    rf"|(?P<suffixed>{NUMBER_MENTION})\s*(?:రూపాయ(?:లు|ల|ి)?|\brupees?\b)",
    re.I,
)
PROFILE_FIELDS_TE = {
    "name": "పేరు", "district": "జిల్లా", "area_acres": "విస్తీర్ణం",
    "soil_type": "నేల రకం", "irrigation_type": "నీటిపారుదల రకం", "crops": "పంటలు",
}
CROPS_TE = {"groundnut": "వేరుశనగ", "red_gram": "కంది", "millets": "చిరుధాన్యాలు"}


def normalize_digits(text: str) -> str:
    return "".join(str(unicodedata.decimal(char)) if char.isdecimal() else char for char in text)


def evidence_amount(evidence: str) -> Decimal | None:
    phrase = normalize_digits(evidence).strip(" .!?").casefold()
    phrase = re.sub(r"(?:రూపాయ(?:లు|ల)?|రూపీ(?:లు)?|rupees?|rs\.?)", "", phrase).strip(" ₹")
    if re.fullmatch(r"\d+(?:,\d+)*(?:\.\d{1,2})?", phrase):
        return Decimal(phrase.replace(",", ""))
    if phrase in TELUGU_DIGITS:
        return Decimal(TELUGU_DIGITS[phrase])
    if phrase in {"వంద", "వందలు", "వందల"}:
        return Decimal(100)
    if phrase in {"వెయ్యి", "వేయి"}:
        return Decimal(1000)
    for word, multiplier in TELUGU_DIGITS.items():
        for scale, scale_value in (("వంద", 100), ("వేల", 1000)):
            if re.fullmatch(rf"{word}\s*{scale}(?:లు|ల)?", phrase):
                return Decimal(multiplier * scale_value)
    return None


def verified_amount(intent: ExtractedIntent, turn: AssistantTurn) -> str | None:
    amount, evidence = intent.amount_rupees, intent.amount_evidence
    if intent.ambiguous_amount:
        return None
    if amount is None or evidence is None:
        return exact_currency_amount(amount, turn)
    if not re.fullmatch(AMOUNT_PATTERN, amount):
        return None
    if evidence_amount(evidence) != Decimal(amount):
        return exact_currency_amount(amount, turn)
    evidence = normalize_digits(evidence).casefold().strip()
    for message in reversed([*turn.context, turn.message]):
        message = normalize_digits(message).casefold()
        numbers = re.findall(NUMBER_MENTION, message)
        if not re.search(rf"(?<!\w){re.escape(evidence)}(?!\w)", message):
            if numbers:
                return exact_currency_amount(amount, turn)
            continue
        if UNCERTAIN.search(message) or len(numbers) > 1:
            return None
        if re.search(r"\d", evidence) and not any(
            Decimal(number.replace(",", "")) == Decimal(amount) for number in numbers
        ):
            return None
        return amount
    return None


def exact_currency_amount(proposed_amount: str | None, turn: AssistantTurn) -> str | None:
    for message in reversed([*turn.context, turn.message]):
        message = normalize_digits(message)
        numbers = re.findall(NUMBER_MENTION, message)
        if not numbers:
            if UNCERTAIN.search(message):
                return None
            continue
        currency = list(CURRENCY_TOKEN.finditer(message))
        if UNCERTAIN.search(message) or len(numbers) != 1 or len(currency) != 1:
            return None
        amount = numbers[0].replace(",", "")
        if not re.fullmatch(AMOUNT_PATTERN, amount):
            return None
        if proposed_amount and (
            not re.fullmatch(AMOUNT_PATTERN, proposed_amount) or Decimal(proposed_amount) != Decimal(amount)
        ):
            return None
        return amount
    return None


def crop_matches(left: str, right: str) -> bool:
    left, right = (re.sub(r"[\s_-]", "", word.casefold()) for word in (left, right))
    return left == right or any(left in aliases and right in aliases for aliases in CROP_ALIASES)


def mentioned_season_crops(seasons: list[dict], turn: AssistantTurn) -> list[dict]:
    for message in reversed([*turn.context, turn.message]):
        text = message.casefold()
        compact = re.sub(r"[\s_-]", "", text)
        matches = []
        for season in seasons:
            crop = re.sub(r"[\s_-]", "", season["crop"].casefold())
            aliases = next((group for group in CROP_ALIASES if crop in group), {crop})
            latin_forms = [season["crop"].casefold(), *(alias for alias in aliases if alias.isascii())]
            if crop in {"redgram", "pigeonpea"}:
                latin_forms.extend(("red gram", "pigeon pea"))
            latin_match = any(re.search(rf"(?<![a-z]){re.escape(form)}(?![a-z])", text) for form in latin_forms)
            telugu_match = any(not alias.isascii() and alias in compact for alias in aliases)
            if latin_match or telugu_match:
                matches.append(season)
        if matches:
            return matches
    return []


def mentioned_categories(turn: AssistantTurn) -> set[str]:
    for message in reversed([*turn.context, turn.message]):
        categories = {category for category, pattern in EXPENSE_TERMS.items() if re.search(pattern, message, re.I)}
        if categories:
            return categories
    return set()


def rupees(paise: int) -> str:
    whole, fractional = divmod(paise, 100)
    return f"{whole}.{fractional:02}" if fractional else str(whole)


def comparison_grounded(intent: ExtractedIntent, turn: AssistantTurn) -> bool:
    comparison = intent.comparison
    if comparison is None:
        return False
    spoken = Counter(
        Decimal(number.replace(",", ""))
        for text in [*turn.context, turn.message]
        for number in re.findall(NUMBER_MENTION, normalize_digits(text))
    )
    required = Counter([Decimal(comparison.area_acres)])
    for crop in comparison.crops:
        required.update(map(Decimal, (
            crop.yield_per_acre, crop.price_per_unit_rupees,
            crop.cost_per_acre_rupees, crop.additional_expenses_rupees,
        )))
    return not (required - spoken)


def clarify(reply: str, next_page=None) -> AssistantAnswer:
    return AssistantAnswer(kind="clarify", reply=reply, next_page=next_page)


def prepare_expense(records: FarmRecords, intent: ExtractedIntent, turn: AssistantTurn) -> AssistantAnswer:
    farm_seasons = records.seasons()
    explicit_seasons = mentioned_season_crops(farm_seasons, turn)
    explicit_crops = {item["crop"].casefold() for item in explicit_seasons}
    if len(explicit_crops) > 1 or (not intent.crop and not explicit_crops):
        return clarify("ఈ ఖర్చు ఏ పంటకు సంబంధించినది?")
    categories = mentioned_categories(turn)
    category = intent.category or (next(iter(categories)) if len(categories) == 1 else None)
    if not category:
        return clarify("ఇది ఏ రకం ఖర్చు? ఉదాహరణకు విత్తనాలు, ఎరువులు లేదా కూలీల ఖర్చా?")
    amount = verified_amount(intent, turn)
    if not amount or not Decimal("0") < Decimal(amount) <= Decimal("100000000"):
        return clarify("ఖర్చు ఎంత? దయచేసి రూపాయల్లో ఒక ఖచ్చితమైన మొత్తాన్ని చెప్పండి.")
    description = intent.description or (CATEGORIES_TE[category] if categories == {category} else None)
    if not description:
        return clarify("ఈ ఖర్చు దేనికి చేశారో క్లుప్తంగా చెప్పండి.")
    seasons = (
        [row for row in farm_seasons if crop_matches(row["crop"], intent.crop)]
        if intent.crop else explicit_seasons
    )
    if explicit_seasons and seasons and not any(row in explicit_seasons for row in seasons):
        return clarify("ఈ ఖర్చు ఏ పంటకు సంబంధించినది?")
    if not seasons:
        return clarify("ఈ పంటకు సీజన్ లేదు. ముందు ఖర్చుల పేజీలో పంట సీజన్‌ను జోడించండి.", "/expenses")
    matches = [row for row in seasons if row["name"].casefold() == intent.season.casefold()] if intent.season else seasons
    if len(matches) != 1:
        options = " లేదా ".join(row["name"] for row in seasons[:5])
        return clarify(f"ఈ ఖర్చు ఏ సీజన్‌కు చెందుతుంది? {options}.")
    season = matches[0]
    expense = ExpenseInput(
        season_id=season["id"], description=description, category=category,
        amount_rupees=amount, spent_on=datetime.now(INDIA_TIME).date(),
    )
    return store_proposal(records, ExpenseProposal(
        action="add_expense", expense=expense, crop=season["crop"], season=season["name"],
    ), "ఈ ఖర్చును నమోదు చేయాలా? వివరాలు చూసి నిర్ధారించండి.")


def prepare_profile(records: FarmRecords, intent: ExtractedIntent) -> AssistantAnswer:
    changes = intent.farm_changes.model_dump(exclude_none=True) if intent.farm_changes else {}
    if not changes:
        return clarify("పొలం వివరాల్లో ఏది మార్చాలి? ఉదాహరణకు జిల్లా లేదా ఎకరాలు చెప్పండి.")
    current = records.profile()
    try:
        updated = FarmProfile.model_validate({**(current or {}), **changes})
    except ValidationError as error:
        field = error.errors()[0]["loc"][0]
        return clarify(f"{PROFILE_FIELDS_TE.get(field, 'పొలం వివరాలు')} సరిగా చెప్పండి.", "/profile")
    previous = FarmProfile.model_validate(current) if current else None
    if previous == updated:
        return AssistantAnswer(kind="reply", reply="ఈ వివరాలు ఇప్పటికే మీ పొలం ప్రొఫైల్‌లో ఉన్నాయి.")
    return store_proposal(records, ProfileProposal(action="update_farm", previous=previous, updated=updated),
                          "పొలం వివరాలను మార్చాలా? మార్పులను చూసి నిర్ధారించండి.")


def store_proposal(records: FarmRecords, proposal: Proposal, question: str) -> AssistantAnswer:
    action_id = uuid4().hex
    records.db.execute(
        """INSERT INTO assistant_actions(id, owner, action, payload, state, expires_at)
           VALUES (?, ?, ?, ?, 'pending', ?)""",
        (action_id, records.owner, proposal.action, proposal.model_dump_json(), int(time.time()) + ACTION_TTL),
    )
    return AssistantAnswer(kind="proposal", reply=question, action=ActionPreview(id=action_id, proposal=proposal))


def prepare_answer(records: FarmRecords, intent: ExtractedIntent, turn: AssistantTurn) -> AssistantAnswer:
    if intent.action == Intent.add_expense:
        return prepare_expense(records, intent, turn)
    if intent.action == Intent.update_farm:
        return prepare_profile(records, intent)
    if intent.action == Intent.total_expenses:
        total = records.summary()["total_paise"]
        return AssistantAnswer(kind="reply", reply=f"మీరు నమోదు చేసిన మొత్తం ఖర్చు {rupees(total)} రూపాయలు.")
    if intent.action == Intent.crop_expenses:
        rows = records.summary()["by_crop"]
        if intent.crop:
            rows = [row for row in rows if crop_matches(row["label"], intent.crop)]
        if not rows:
            return AssistantAnswer(kind="reply", reply="ఈ వివరాలకు సరిపోయే ఖర్చులు ఇంకా నమోదు కాలేదు.", next_page="/expenses")
        parts = [f"{row['label']} పంటకు {rupees(row['amount_paise'])} రూపాయలు" for row in rows[:10]]
        reply = "నమోదైన పంటల ఖర్చులు. " + ". ".join(parts) + "."
        if len(rows) > 10:
            reply += "మిగిలిన పంటల వివరాలు ఖర్చుల పేజీలో చూడండి."
        return AssistantAnswer(kind="reply", reply=reply, next_page="/expenses")
    if intent.action == Intent.compare_profitability:
        if intent.comparison is None or not comparison_grounded(intent, turn):
            profile = records.profile()
            area = (
                f"మీ పొలం వివరాల్లో {profile['area_acres']} ఎకరాలు ఉన్నాయి. అదే విస్తీర్ణం వాడాలా? "
                if profile else "ఎన్ని ఎకరాలకు పోల్చాలో చెప్పండి. "
            )
            answer = clarify(
                area + "ప్రతి పంటకు దిగుబడి యూనిట్, అంచనా దిగుబడి, అమ్మకం ధర, "
                "ఎకరాకు సాగు ఖర్చు, అదనపు ఖర్చులు చెప్పండి. లేదా పోలిక పేజీలో నమోదు చేయండి.",
                "/profitability",
            )
            answer.sources = [SOURCES["farm_budget"].reference]
            return answer
        comparison = calculate_comparison(intent.comparison)
        outcomes = []
        for crop in comparison.crops:
            amount = f"{abs(crop.profit_rupees):.2f}"
            outcome = "నష్టం" if crop.profit_rupees < 0 else "లాభం"
            outcomes.append(f"{CROPS_TE[crop.crop.value]} పంటకు అంచనా {outcome} {amount} రూపాయలు.")
        return AssistantAnswer(
            kind="comparison", reply="మీ అంచనాల ప్రకారం. " + " ".join(outcomes),
            comparison=comparison, comparison_input=intent.comparison,
            next_page="/profitability",
            sources=[SOURCES["farm_budget"].reference],
        )
    raise ValueError("General replies are handled separately.")


def decide_action(records: FarmRecords, action_id: str, decision: str) -> AssistantAnswer:
    # The caller holds a SQLite write transaction through both the mutation and its receipt.
    row = records.db.execute(
        "SELECT payload, state, expires_at, receipt_te FROM assistant_actions WHERE id = ? AND owner = ?",
        (action_id, records.owner),
    ).fetchone()
    if not row:
        raise MissingRecord("Proposed action not found.")
    if row["state"] == "confirmed":
        if decision != "confirm":
            raise RecordConflict("This action is already confirmed.")
        return AssistantAnswer(kind="confirmed", reply=row["receipt_te"])
    if row["state"] == "cancelled":
        if decision != "cancel":
            raise RecordConflict("This action was cancelled.")
        return AssistantAnswer(kind="cancelled", reply=row["receipt_te"])
    if decision == "cancel":
        status, receipt = "cancelled", "ఈ చర్య రద్దయింది. ఏ వివరాలూ మార్చలేదు."
    else:
        if row["expires_at"] <= int(time.time()):
            raise RecordConflict("This proposal expired. Make a new request.")
        proposal = PROPOSAL_ADAPTER.validate_json(row["payload"])
        if isinstance(proposal, ExpenseProposal):
            season = records.season(proposal.expense.season_id)
            if season["crop"] != proposal.crop or season["name"] != proposal.season:
                raise RecordConflict("The crop season changed. Review a new proposal.")
            records.save_expense(proposal.expense)
            receipt = (
                f"{proposal.crop} పంటకు {CATEGORIES_TE[proposal.expense.category.value]} ఖర్చు "
                f"{proposal.expense.amount_rupees} రూపాయలు నమోదు చేశాను."
            )
        else:
            profile = records.profile()
            current = FarmProfile.model_validate(profile) if profile else None
            if current != proposal.previous:
                raise RecordConflict("The farm profile changed. Review a new proposal.")
            records.save_profile(proposal.updated)
            receipt = "మీ పొలం వివరాలను విజయవంతంగా మార్చాను."
        status = "confirmed"
    records.db.execute(
        "UPDATE assistant_actions SET state = ?, receipt_te = ?, payload = '{}' WHERE id = ? AND owner = ?",
        (status, receipt, action_id, records.owner),
    )
    return AssistantAnswer(kind=status, reply=receipt)

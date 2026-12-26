import re
import time
import unicodedata
from hashlib import sha256
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

from pydantic import TypeAdapter, ValidationError

from backend.models.assistant import (
    ActionPreview, AssistantAnswer, AssistantTurn, BudgetProposal, ExpenseBatch, ExpenseCandidate, ExpenseProposal, ExtractedIntent,
    IncomeProposal, Intent, InventoryProposal, ProfileProposal, Proposal, ReminderProposal, SaleProposal,
)
from backend.models.farm import ExpenseInput, FarmProfile
from backend.models.bookkeeping import BudgetLimit
from backend.services.budgeting import budget_report, set_limit
from backend.models.finance import FinancialQuery, SaleDraft
from backend.services.finance import Finance, period_bounds, previous_bounds, totals
from backend.models.management import Income, InventoryItem, Reminder
from backend.services.farm_management import COLLECTIONS, FarmManagement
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
    r"\b(?:or|about|around|roughly|between|approximately)\b|\d\s*(?:[-–/]|\bto\b)\s*\d", re.I,
)
NEGATIVE = re.compile(r"[-−]\s*\d|\b(?:minus|negative)\b|మైనస్", re.I)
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
    "harvesting": "కోత", "other": "ఇతర", "pesticides": "పురుగుమందులు",
    "land_rental": "భూమి కౌలు", "electricity": "విద్యుత్", "diesel": "డీజిల్",
}
EXPENSE_TERMS = {
    "seeds": r"\bseeds?\b|విత్తన",
    "fertilizer": r"\bfertili[sz]ers?\b|ఎరువ",
    "labour": r"\blabou?r\b|కూలీ|కూలి|కూలీల",
    "irrigation": r"\birrigation\b|నీటిపారుదల|సాగునీటి",
    "equipment": r"\b(?:equipment|machinery)\b|పరికర|యంత్ర",
    "transport": r"\btransport(?:ation)?\b|రవాణా",
    "harvesting": r"\bharvest(?:ing)?\b|కోత",
    "pesticides": r"\bpesticides?\b|పురుగుమంద",
    "land_rental": r"\bland rent(?:al)?\b|కౌలు",
    "electricity": r"\belectricity\b|విద్యుత్|కరెంట్",
    "diesel": r"\bdiesel\b|డీజిల్",
    "other": r"\bother expenses?\b|ఇతర ఖర్చ",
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
    evidence_values = clause_amounts(evidence)
    supported_value = evidence_amount(evidence) == Decimal(amount) or (
        len(evidence_values) == 1 and Decimal(evidence_values[0].replace(",", "")) == Decimal(amount)
    )
    if not supported_value:
        return exact_currency_amount(amount, turn)
    evidence = normalize_digits(evidence).casefold().strip()
    for message in reversed([*turn.context, turn.message]):
        message = normalize_digits(message).casefold()
        numbers = clause_amounts(message)
        if not re.search(rf"(?<!\w){re.escape(evidence)}(?!\w)", message):
            if numbers:
                return exact_currency_amount(amount, turn)
            continue
        if UNCERTAIN.search(message) or len(numbers) > 1 or NEGATIVE.search(message):
            return None
        if not any(
            Decimal(number.replace(",", "")) == Decimal(amount) for number in numbers
        ) and (numbers or re.search(r"[0-9]|[a-z]", evidence, re.I)):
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
        if UNCERTAIN.search(message) or len(numbers) != 1 or len(currency) != 1 or NEGATIVE.search(message):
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
            season_match = season["name"].casefold() in text
            if latin_match or telugu_match or season_match:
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
    whole, fractional = divmod(abs(paise), 100)
    amount = f"{whole}.{fractional:02}" if fractional else str(whole)
    return "-" + amount if paise < 0 else amount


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


def localized(turn: AssistantTurn, te: str, en: str) -> str:
    return en if turn.reply_language == "en-IN" else te


ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
DATE_WORD = re.compile(r"\b(?:yesterday|today|tomorrow)\b|నిన్న|ఈరోజు|ఈ రోజు|రేపు", re.I)


def said_dates(message: str) -> set[date]:
    today = datetime.now(INDIA_TIME).date()
    dates = {date.fromisoformat(value) for value in ISO_DATE.findall(normalize_digits(message))}
    for match in DATE_WORD.finditer(message):
        offsets = {"yesterday": -1, "నిన్న": -1, "tomorrow": 1, "రేపు": 1}
        dates.add(today + timedelta(days=offsets.get(match.group().lower(), 0)))
    return dates


def transaction_date(candidate, line: str, turn: AssistantTurn, *, required: bool = False) -> date | None:
    try:
        dates = said_dates(line) or set().union(*(said_dates(msg) for msg in [turn.message, *turn.context]))
    except ValueError:
        return None
    if len(dates) > 1 or (dates and candidate.transaction_date and dates != {candidate.transaction_date}):
        return None
    if dates:
        return next(iter(dates))
    text = " ".join([line, turn.message, *turn.context])
    if required or re.search(
        r"\b(?:last|next)\s+(?:week|month|mon|tue|wed|thu|fri|sat|sun)\w*"
        r"|\b\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\b"
        r"|\b\d{1,2}(?:st|nd|rd|th)?\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*\b"
        r"|గత వారం|గత నెల|మొన్న|ఎల్లుండి", text, re.I
    ):
        return None
    # A date omitted in the command uses the server's farm-local date.
    return datetime.now(INDIA_TIME).date()


def amount_text(message: str, seasons: list) -> str:
    text = ISO_DATE.sub("", normalize_digits(message))
    for season in seasons:
        text = re.sub(re.escape(normalize_digits(season["name"])), "", text, flags=re.I)
    return text


def batch_clauses(message: str) -> list[str]:
    terms = "|".join(EXPENSE_TERMS.values())
    pieces = [clause.strip() for clause in re.split(
        rf"\s*(?:;|,(?!\d)|\band\b(?=\s+(?:{terms}))|మరియు)\s*",
        normalize_digits(message), flags=re.I,
    ) if clause.strip()]
    if len(pieces) != 1:
        return pieces
    categories = list(re.finditer(terms, pieces[0], re.I))
    if len(categories) < 2 or not re.search(NUMBER_MENTION, pieces[0][categories[0].end():categories[1].start()]):
        return pieces
    # A category boundary is safe when the next category is immediately preceded by the previous amount.
    boundaries = [
        match.start() for match in categories[1:]
        if re.search(r"\d\s*(?:రూపాయలు\s*)?(?:rupees?\s*)?$", pieces[0][:match.start()], re.I)
    ]
    if len(boundaries) != len(categories) - 1:
        return pieces
    offsets = [0, *boundaries, len(pieces[0])]
    return [pieces[0][start:end].strip() for start, end in zip(offsets, offsets[1:])]



ENGLISH_UNITS = {word: value for value, word in enumerate("""
zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen
fifteen sixteen seventeen eighteen nineteen
""".split())}
ENGLISH_TENS = dict(zip("twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20, 100, 10)))
ENGLISH_NUMBER = re.compile(
    r"\b(?:" + "|".join([*ENGLISH_UNITS, *ENGLISH_TENS, "hundred", "thousand", "lakh", "million"]) +
    r")(?:[- ]+(?:and[- ]+)?(?:" + "|".join([*ENGLISH_UNITS, *ENGLISH_TENS, "hundred", "thousand", "lakh", "million"]) + r"))*\b",
    re.I,
)


def clause_amounts(clause: str) -> list[str]:
    numbers = re.findall(NUMBER_MENTION, clause)
    if any("," in number and not re.fullmatch(
        r"(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})*,\d{3})(?:\.\d+)?", number
    ) for number in numbers):
        return []
    for match in ENGLISH_NUMBER.finditer(clause):
        words = match.group().lower().replace("-", " ").split()
        # Reject standalone scales without an explicit multiplier.
        if words[0] in {"hundred", "thousand", "lakh", "million"}:
            return []
        value = part = 0
        last_scale = 10**9
        previous = ""
        for word in words:
            if word == "and":
                continue
            if word == "hundred":
                if not 1 <= part <= 9:
                    return []
                part *= 100
            elif word in {"thousand", "lakh", "million"}:
                scale = {"thousand": 1000, "lakh": 100000, "million": 1000000}[word]
                if not part or scale >= last_scale:
                    return []
                value += part * scale
                part = 0
                last_scale = scale
            else:
                if previous in ENGLISH_UNITS or (
                    previous in ENGLISH_TENS and (word in ENGLISH_TENS or ENGLISH_UNITS[word] >= 10)
                ):
                    return []
                part += ENGLISH_UNITS.get(word, ENGLISH_TENS.get(word, 0))
            previous = word
        numbers.append(str(value + part))
    return numbers


def prepare_batch(records: FarmRecords, intent: ExtractedIntent, turn: AssistantTurn) -> AssistantAnswer | None:
    seasons = records.seasons()
    candidates = [batch_clauses(turn.message)]
    if not clause_amounts(amount_text(turn.message, seasons)) and not any(
        re.search(term, turn.message, re.I) for term in EXPENSE_TERMS.values()
    ):
        candidates.extend(batch_clauses(text) for text in reversed(turn.context))
    source, clauses = next(((index, parts) for index, parts in enumerate(candidates) if len(parts) >= 2 and
                           sum(bool(clause_amounts(amount_text(part, seasons))) for part in parts) >= 2), (0, []))
    # When the latest message names a crop or season, the earlier purchase clauses are the source of truth.
    # A tool can omit or rephrase them while interpreting the short follow-up.
    extracted = intent.expenses if source == 0 else []
    if not clauses and not intent.expenses and not (
        len(mentioned_categories(turn)) > 1 and bool(re.search(NUMBER_MENTION, normalize_digits(turn.message)))
    ):
        return None
    ambiguous = localized(turn,
        "ప్రతి ఖర్చును వేరుగా, దాని రకం మరియు ఖచ్చితమైన మొత్తంతో చెప్పండి.",
        "Please list each expense separately with one category and one exact amount.")
    if (source == 0 and intent.ambiguous_amount) or not 2 <= len(clauses) <= 10 or any(
        entry.ambiguous_amount for entry in extracted
    ):
        return clarify(ambiguous)
    if extracted and len(extracted) != len(clauses):
        return clarify(ambiguous)
    shared = mentioned_season_crops(seasons, turn)
    items = []
    for index, clause in enumerate(clauses):
        cleaned = amount_text(clause, seasons)
        numbers = clause_amounts(cleaned)
        categories = [key for key, pattern in EXPENSE_TERMS.items() if re.search(pattern, clause, re.I)]
        if len(numbers) != 1 or len(categories) != 1 or UNCERTAIN.search(cleaned) or NEGATIVE.search(cleaned):
            return clarify(ambiguous)
        amount = numbers[0].replace(",", "")
        if not re.fullmatch(AMOUNT_PATTERN, amount) or not 0 < Decimal(amount) <= Decimal("100000000"):
            return clarify(ambiguous)
        category = categories[0]
        line_turn = AssistantTurn(message=clause)
        matches = mentioned_season_crops(seasons, line_turn) or shared
        local_seasons = [row for row in matches if row["name"].casefold() in clause.casefold()]
        shared_seasons = [row for row in matches if any(row["name"].casefold() in msg.casefold()
                          for msg in [turn.message, *turn.context])]
        matches = local_seasons or shared_seasons or matches
        # The model may resolve a named season, but it may not supply unstated farm IDs.
        candidate = extracted[index] if extracted else ExpenseCandidate()
        if extracted and candidate.crop and (
            len({row["crop"].casefold() for row in matches}) != 1
            or not all(crop_matches(row["crop"], candidate.crop) for row in matches)
        ):
            return clarify(localized(turn, "ప్రతి ఖర్చుకు పంటను స్పష్టంగా చెప్పండి.", "Please identify the crop for each expense."))
        if candidate.category and candidate.category != category:
            return clarify(ambiguous)
        if candidate.amount_rupees and (
            not re.fullmatch(AMOUNT_PATTERN, candidate.amount_rupees)
            or Decimal(candidate.amount_rupees) != Decimal(amount)
        ):
            return clarify(ambiguous)
        if len(matches) != 1:
            return clarify(localized(turn, "ఈ ఖర్చులు ఏ పంటకు, ఏ సీజన్‌కు చెందుతాయి?",
                                     "Which crop and saved season should these expenses go under?"), "/expenses")
        season = matches[0]
        spent_on = transaction_date(candidate, clause, turn)
        if spent_on is None:
            return clarify(localized(turn, "ప్రతి ఖర్చు తేదీ స్పష్టంగా చెప్పండి.", "Please give the date for each expense."))
        expense = expense_input(season["id"], category, amount, spent_on, candidate, turn)
        items.append(ExpenseProposal(action="add_expense", expense=expense, crop=season["crop"], season=season["name"]))
    total = sum(int(Decimal(item.expense.amount_rupees) * 100) for item in items)
    return store_proposal(records, ExpenseBatch(action="expense_batch", items=items, total_paise=total),
                          localized(turn, "ఖర్చులన్నీ చూసి నిర్ధారించండి.", "Review all expenses before confirming."), turn)


def expense_input(season_id, category, amount, spent_on, candidate, turn):
    te = candidate.description_te or CATEGORIES_TE[category]
    en = candidate.description_en or category.replace("_", " ").capitalize()
    if candidate.description:
        if re.search(r"[\u0c00-\u0c7f]", candidate.description):
            te = candidate.description_te or candidate.description
        else:
            en = candidate.description_en or candidate.description
    return ExpenseInput(season_id=season_id, category=category, amount_rupees=amount,
                        spent_on=spent_on, description=candidate.description or localized(turn, te, en),
                        description_te=te, description_en=en)


def prepare_expense(records: FarmRecords, intent: ExtractedIntent, turn: AssistantTurn) -> AssistantAnswer:
    batch = prepare_batch(records, intent, turn)
    if batch is not None:
        return batch
    farm_seasons = records.seasons()
    explicit_seasons = mentioned_season_crops(farm_seasons, turn)
    explicit_crops = {item["crop"].casefold() for item in explicit_seasons}
    if len(explicit_crops) > 1 or (not intent.crop and not explicit_crops):
        return clarify(localized(turn, "ఈ ఖర్చు ఏ పంటకు సంబంధించినది?", "Which crop is this expense for?"))
    categories = mentioned_categories(turn)
    if len(categories) > 1 or (intent.category and categories and intent.category not in categories):
        return clarify(localized(turn, "ఖర్చు రకాన్ని స్పష్టంగా చెప్పండి.", "Please specify the expense category."))
    category = intent.category or (next(iter(categories)) if len(categories) == 1 else None)
    if not category:
        return clarify(localized(turn, "ఇది ఏ రకం ఖర్చు? ఉదాహరణకు విత్తనాలు, ఎరువులు లేదా కూలీల ఖర్చా?", "Which expense category is this, such as seeds, fertilizer, or labour?"))
    amount_turn = turn.model_copy(update={
        "message": amount_text(turn.message, farm_seasons),
        "context": [amount_text(msg, farm_seasons) for msg in turn.context],
    })
    amount = verified_amount(intent, amount_turn)
    if not amount or not Decimal("0") < Decimal(amount) <= Decimal("100000000"):
        return clarify(localized(turn, "ఖర్చు ఎంత? దయచేసి రూపాయల్లో ఒక ఖచ్చితమైన మొత్తాన్ని చెప్పండి.", "What was the exact amount in rupees?"))
    description = intent.description or (CATEGORIES_TE[category] if categories == {category} else None)
    if not description:
        return clarify(localized(turn, "ఈ ఖర్చు దేనికి చేశారో క్లుప్తంగా చెప్పండి.", "What was this expense for?"))
    seasons = (
        [row for row in farm_seasons if crop_matches(row["crop"], intent.crop)]
        if intent.crop else explicit_seasons
    )
    if explicit_seasons and seasons and not any(row in explicit_seasons for row in seasons):
        return clarify(localized(turn, "ఈ ఖర్చు ఏ పంటకు సంబంధించినది?", "Which crop is this expense for?"))
    if not seasons:
        return clarify(localized(turn, "ఈ పంటకు సీజన్ లేదు. ముందు ఖర్చుల పేజీలో పంట సీజన్‌ను జోడించండి.", "Add a season for this crop on the expenses page first."), "/expenses")
    named = [row for row in seasons if any(row["name"].casefold() in msg.casefold() for msg in [turn.message, *turn.context])]
    matches = named or seasons
    if intent.season and len(matches) == 1 and matches[0]["name"].casefold() != intent.season.casefold():
        matches = []
    if len(matches) != 1:
        options = " లేదా ".join(row["name"] for row in seasons[:5])
        return clarify(localized(turn, f"ఈ ఖర్చు ఏ సీజన్‌కు చెందుతుంది? {options}.", "Which season is this expense for? " + " or ".join(row["name"] for row in seasons[:5])))
    season = matches[0]
    spent_on = transaction_date(intent, turn.message, turn)
    if spent_on is None:
        return clarify(localized(turn, "ఖర్చు తేదీ స్పష్టంగా చెప్పండి.", "Please give the expense date."))
    expense = expense_input(season["id"], category, amount, spent_on, intent, turn)
    return store_proposal(records, ExpenseProposal(
        action="add_expense", expense=expense, crop=season["crop"], season=season["name"],
    ), localized(turn, "ఈ ఖర్చును నమోదు చేయాలా? వివరాలు చూసి నిర్ధారించండి.", "Review this expense before confirming."), turn)


def prepare_profile(records: FarmRecords, intent: ExtractedIntent, turn: AssistantTurn) -> AssistantAnswer:
    changes = intent.farm_changes.model_dump(exclude_none=True) if intent.farm_changes else {}
    if not changes:
        return clarify(localized(turn, "పొలం వివరాల్లో ఏది మార్చాలి? ఉదాహరణకు జిల్లా లేదా ఎకరాలు చెప్పండి.", "Which farm detail should change? For example, district or acreage."))
    current = records.profile()
    try:
        updated = FarmProfile.model_validate({**(current or {}), **changes})
    except ValidationError as error:
        field = error.errors()[0]["loc"][0]
        return clarify(localized(turn, f"{PROFILE_FIELDS_TE.get(field, 'పొలం వివరాలు')} సరిగా చెప్పండి.", f"Please provide a valid value for {field.replace('_', ' ')}."), "/profile")
    previous = FarmProfile.model_validate(current) if current else None
    if previous == updated:
        return AssistantAnswer(kind="reply", reply=localized(turn, "ఈ వివరాలు ఇప్పటికే మీ పొలం ప్రొఫైల్‌లో ఉన్నాయి.", "Your profile already has these details."))
    return store_proposal(records, ProfileProposal(action="update_farm", previous=previous, updated=updated),
                          localized(turn, "పొలం వివరాలను మార్చాలా? మార్పులను చూసి నిర్ధారించండి.", "Review the farm profile changes before confirming."), turn)


def request_action_id(records: FarmRecords, request_id: str) -> str:
    return sha256(f"{records.owner}:{request_id}".encode()).hexdigest()[:32]


def replay_proposal(records: FarmRecords, request_id: str | None, question: str) -> AssistantAnswer | None:
    if not request_id:
        return None
    action_id = request_action_id(records, request_id)
    prior = records.db.execute(
        "SELECT payload,state,receipt_te,expires_at FROM assistant_actions WHERE id=? AND owner=?",
        (action_id, records.owner),
    ).fetchone()
    if not prior:
        return None
    if prior["state"] != "pending":
        return AssistantAnswer(kind=prior["state"], reply=prior["receipt_te"])
    if prior["expires_at"] <= int(time.time()):
        raise RecordConflict("This proposal expired. Make a new request.")
    return AssistantAnswer(kind="proposal", reply=question,
                           action=ActionPreview(id=action_id, proposal=PROPOSAL_ADAPTER.validate_json(prior["payload"])))


def store_proposal(records: FarmRecords, proposal: Proposal, question: str, turn: AssistantTurn) -> AssistantAnswer:
    action_id = request_action_id(records, turn.request_id) if turn.request_id else uuid4().hex
    prior = replay_proposal(records, turn.request_id, question)
    if prior:
        return prior
    records.db.execute(
        """INSERT INTO assistant_actions(id, owner, action, payload, state, expires_at)
           VALUES (?, ?, ?, ?, 'pending', ?)""",
        (action_id, records.owner, "add_expense" if isinstance(proposal, ExpenseBatch) else proposal.action,
         proposal.model_dump_json(), int(time.time()) + ACTION_TTL),
    )
    return AssistantAnswer(kind="proposal", reply=question, action=ActionPreview(id=action_id, proposal=proposal))


def management_answer(records: FarmRecords, intent: ExtractedIntent, turn: AssistantTurn) -> AssistantAnswer:
    service = FarmManagement(records)
    if intent.action == Intent.financial_summary:
        row = service.financial_report()["totals"]
        expenses, income, net = (rupees(row[key]) for key in ("expenses_paise", "income_paise", "net_paise"))
        return AssistantAnswer(kind="reply", next_page="/reports", reply=localized(turn,
            f"నమోదైన ఖర్చులు {expenses}, అందిన ఆదాయం {income}, నికర నగదు {net} రూపాయలు.",
            f"Recorded expenses: {expenses} rupees. Cash received: {income} rupees. Net cash: {net} rupees."))
    if intent.action in (Intent.list_inventory, Intent.list_reminders):
        inventory = intent.action == Intent.list_inventory
        rows = service.list(COLLECTIONS["inventory" if inventory else "reminders"], 100, 0)
        lines = ([f"{row['name']}: {Decimal(row['quantity_milli']) / 1000} {row['unit']}" for row in rows[:8]]
                 if inventory else [f"{row['title']}: {row['due_on']}" for row in rows if not row["completed"]][:8])
        return AssistantAnswer(kind="reply", next_page="/inventory" if inventory else None,
            reply=". ".join(lines) if lines else localized(turn, "నమోదులు లేవు.", "There are no matching records."))
    evidence = " ".join([turn.message, *turn.context]).casefold()
    if intent.action == Intent.add_income:
        seasons = records.seasons()
        matches = mentioned_season_crops(seasons, turn)
        named = [row for row in matches if row["name"].casefold() in evidence]
        matches = named or matches
        if len(matches) != 1:
            return clarify(localized(turn, "ఈ ఆదాయం ఏ పంట, సీజన్‌ది?", "Which crop and saved season is the income for?"), "/income")
        cleaned = turn.model_copy(update={"message": amount_text(turn.message, seasons),
            "context": [amount_text(msg, seasons) for msg in turn.context]})
        amount = verified_amount(intent, cleaned)
        received = transaction_date(intent, turn.message, turn)
        if not amount or not intent.income_category or not received:
            return clarify(localized(turn, "ఆదాయం మొత్తం, రకం, తేదీ చెప్పండి.", "What were the exact income amount, category, and date?"))
        season = matches[0]
        try:
            income = Income(season_id=season["id"], amount_paise=int(Decimal(amount) * 100),
                category=intent.income_category, received_on=received,
                description_te=intent.description_te or "అందిన ఆదాయం",
                description_en=intent.description_en or "Income received")
        except ValidationError:
            return clarify(localized(turn, "సరైన ఆదాయ వివరాలు చెప్పండి.", "Please give valid income details."))
        proposal = IncomeProposal(action="add_income", income=income, crop=season["crop"], season=season["name"])
    elif intent.action == Intent.add_reminder:
        due = transaction_date(intent, turn.message, turn, required=True)
        if not due or not intent.reminder_title:
            return clarify(localized(turn, "ఏ పని గుర్తు చేయాలి? ఏ తేదీన?", "What should I remind you about, and on which date?"))
        proposal = ReminderProposal(action="add_reminder", reminder=Reminder(title=intent.reminder_title, due_on=due))
    else:
        quantity = intent.inventory_quantity
        if not quantity or not re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,3})?", quantity) or not (
            intent.inventory_name and intent.inventory_unit and intent.inventory_unit.casefold() in evidence
            and Decimal(quantity) in {Decimal(number.replace(",", "")) for number in clause_amounts(evidence)}
            and not UNCERTAIN.search(evidence) and not NEGATIVE.search(evidence)
        ) or Decimal(quantity) > 1_000_000_000:
            return clarify(localized(turn, "వస్తువు పేరు, ఖచ్చితమైన పరిమాణం, యూనిట్ చెప్పండి.",
                                     "What are the item name, exact quantity, and unit?"))
        proposal = InventoryProposal(action="add_inventory", inventory=InventoryItem(
            name=intent.inventory_name, unit=intent.inventory_unit, quantity_milli=int(Decimal(quantity) * 1000)))
    return store_proposal(records, proposal,
                          localized(turn, "వివరాలు చూసి నిర్ధారించండి.", "Review these details before confirming."), turn)


UNITS = {
    "kg": r"\b(?:kgs?|kilograms?|kilos?)\b|కిలో",
    "quintal": r"\bquintals?\b|క్వింటా",
    "tonne": r"\b(?:tonnes?|tons?)\b|టన్న",
}
UNIT_WORDS = {
    "kg": (r"(?:kgs?|kilograms?|kilos?)", "కిలో"),
    "quintal": (r"quintals?", "క్వింటా"),
    "tonne": (r"(?:tonnes?|tons?)", "టన్న"),
}


def stated_sale_numbers(evidence: str, unit: str):
    english, telugu = UNIT_WORDS[unit]
    unit_word = rf"(?:\b{english}\b|{telugu}[\u0c00-\u0c7f\u200c\u200d-]*)"
    currency = r"(?:₹|\brs\.?\s*)?"
    telugu_per = rf"(?:{telugu}[\u0c00-\u0c7f\u200c\u200d-]*?|\b{english}\b[-\u200c\u200d\s]*)(?:కు|కి)"
    prices = re.compile(
        rf"(?:\bper\s+{unit_word}|{telugu_per})\s*{currency}(?P<after>{NUMBER_MENTION})"
        rf"|{currency}(?P<before>{NUMBER_MENTION})\s*(?:rupees?\s*)?(?:/|\bper\s+){unit_word}", re.I,
    )
    matches = list(prices.finditer(evidence))
    price = {Decimal((match['after'] or match['before']).replace(",", "")) for match in matches}
    quantity_text = prices.sub(" ", evidence)
    quantities = {Decimal(match.replace(",", "")) for match in re.findall(
        rf"({NUMBER_MENTION})\s*{unit_word}", quantity_text, re.I,
    )}
    return (next(iter(quantities)) if len(quantities) == 1 else None,
            next(iter(price)) if len(price) == 1 else None)


def sale_number(value, quote, evidence, *, scale):
    if not value or not re.fullmatch(r"\d{1,9}(?:\.\d{1," + str(scale) + r"})?", value):
        return None
    expected = Decimal(value)
    if quote:
        phrase = normalize_digits(quote).casefold()
        numbers = clause_amounts(phrase)
        if phrase in evidence and len(numbers) == 1 and Decimal(numbers[0].replace(",", "")) == expected:
            return expected
    return None


def prepare_sale(records, intent, turn):
    service = Finance(records)
    seasons = records.seasons()
    matches = mentioned_season_crops(seasons, turn)
    evidence = " ".join([turn.message, *turn.context]).casefold()
    if intent.season:
        named = [row for row in matches if row["name"].casefold() == intent.season.casefold()
                 and row["name"].casefold() in evidence]
        matches = named or matches
    else:
        named = [row for row in matches if row["name"].casefold() in evidence]
        matches = named or matches
    if len(matches) != 1:
        return clarify(localized(turn, "అమ్మకం ఏ పంటకు, ఏ సీజన్‌కు చెందుతుంది?", "Which crop and saved season is this sale for?"), "/income")
    evidence = normalize_digits(evidence)
    units = {unit for unit, pattern in UNITS.items() if re.search(pattern, evidence, re.I)}
    unit = next(iter(units)) if len(units) == 1 else None
    original = amount_text(evidence, seasons)
    stated_quantity, stated_price = stated_sale_numbers(original, unit) if unit else (None, None)
    quantity = stated_quantity or sale_number(intent.sale_quantity, intent.sale_quantity_evidence, evidence, scale=3)
    price = stated_price or sale_number(intent.sale_price, intent.sale_price_evidence, evidence, scale=2)
    if not quantity or not price or not unit or (intent.sale_unit and intent.sale_unit != unit) or (
        intent.ambiguous_amount or UNCERTAIN.search(original) or NEGATIVE.search(original)
        or price * 100 != (price * 100).to_integral_value()
    ):
        return clarify(localized(turn, "ఎంత పరిమాణం, ఏ యూనిట్, యూనిట్‌కు ఖచ్చితంగా ఎంత ధర?", "What were the exact quantity, unit, and price per unit?"))
    if not (stated_quantity and stated_price) and intent.sale_quantity_evidence == intent.sale_price_evidence:
        return clarify(localized(turn, "పరిమాణం, యూనిట్ ధర వేరుగా చెప్పండి.", "Specify the quantity and unit price separately."))
    buyer = intent.sale_buyer
    named_buyer = re.fullmatch(r"(?:buyer(?:\s+is)?|కొనుగోలుదారు)\s*[:\-]?\s*(.{1,80})", turn.message.strip(" .!?"), re.I)
    if named_buyer:
        buyer = named_buyer[1].strip()
    if not buyer or buyer.casefold() not in evidence:
        return clarify(localized(turn, "ఎవరికి అమ్మారు? కొనుగోలుదారు పేరు చెప్పండి.", "Who bought the crop? Please give the buyer’s name."))
    buyers = service.buyer_matches(buyer)
    if len(buyers) > 1:
        return clarify(localized(turn, "ఈ పేరుతో ఒకటి కంటే ఎక్కువ మంది ఉన్నారు. అమ్మకాల పేజీలో ఎంచుకోండి.",
                                 "Several buyers have that name. Select the buyer on the sales page."), "/income")
    received = sale_number(intent.sale_received, intent.sale_received_evidence, evidence, scale=2)
    if intent.sale_received is not None and received is None:
        return clarify(localized(turn, "ఎంత చెల్లింపు అందింది?", "How much payment did you actually receive?"))
    sold_on = transaction_date(intent, turn.message, turn)
    if sold_on is None:
        return clarify(localized(turn, "అమ్మిన తేదీ చెప్పండి.", "What date did the sale take place?"))
    try:
        draft = SaleDraft(season_id=matches[0]["id"], buyer_id=buyers[0]["id"] if buyers else None,
                          buyer_name=None if buyers else buyer, sale_on=sold_on, quantity=quantity,
                          unit=unit, price_paise=int(price * 100), received_paise=int((received or 0) * 100))
    except ValidationError:
        return clarify(localized(turn, "పరిమాణం, ధర, అందిన చెల్లింపు మళ్లీ చూడండి.", "Please check the quantity, price and payment."))
    quote = service.quote(draft)
    proposal = SaleProposal(action="record_sale", **quote)
    amount = rupees(proposal.amount_paise)
    pending = rupees(proposal.pending_paise)
    return store_proposal(records, proposal, localized(turn,
        f"అమ్మకం విలువ {amount} రూపాయలు. రావాల్సింది {pending} రూపాయలు. చూసి నిర్ధారించండి.",
        f"Sale value: {amount} rupees. Pending payment: {pending} rupees. Review and confirm."), turn)


METRIC_NAMES = {
    "expenses": ("Recorded expenses", "నమోదైన ఖర్చులు"),
    "profit": ("Recorded profit or loss", "నమోదైన లాభం లేదా నష్టం"),
    "sales": ("Booked sales", "నమోదైన అమ్మకాలు"),
    "cash": ("Cash received", "అందిన నగదు"),
    "pending": ("Payments pending now", "ప్రస్తుతం రావాల్సిన చెల్లింపులు"),
}


def financial_answer(records, query: FinancialQuery, turn):
    service = Finance(records)
    seasons = records.seasons()
    date_now = datetime.now(INDIA_TIME).date()
    start, end = period_bounds(query.period, date_now)
    if query.period == "custom":
        start, end = query.start_on, query.end_on
    if not query.crops and not query.season:
        matched = mentioned_season_crops(seasons, turn)
    else:
        matched = [row for row in seasons if (not query.crops or any(crop_matches(row["crop"], crop) for crop in query.crops))
                   and (not query.season or row["name"].casefold() == query.season.casefold())]
        if not matched or any(not any(crop_matches(row["crop"], crop) for row in matched) for crop in query.crops):
            return clarify(localized(turn, "సేవ్ చేసిన పంట లేదా సీజన్ పేరు చెప్పండి.", "Please give the saved crop or season name."))
    season_ids = [row["id"] for row in matched] if matched else None
    reference = re.search(r"ఈ పంట|ఈ సీజన్|\bthis (?:crop|season)\b", turn.message, re.I)
    if (query.period == "this_season" or reference) and not query.season:
        active = service.open_season_ids()
        choices = [row for row in (matched or seasons) if row["id"] in active]
        if len(choices) != 1:
            examples = ", ".join(row["crop"] + " / " + row["name"] for row in choices[:4])
            return clarify(localized(turn, "ఏ పంట, సీజన్ గురించి అడుగుతున్నారు?", "Which crop and season do you mean?") +
                           (" " + examples if examples else ""))
        season_ids = [choices[0]["id"]]
    measure = query.metric + "_paise"
    group_by = "category" if query.top_only and query.metric == "expenses" else query.group_by
    if group_by == "category" and query.metric != "expenses":
        group_by = "total"
    if len(query.crops) > 1 and group_by == "total":
        group_by = "crop"
    ledger = service.ledger(season_ids, start, end, query.category)
    kinds = {"profit": {"sales", "expenses"}, "expenses": {"expenses"}, "sales": {"sales"}, "cash": {"cash"}, "pending": {"pending"}}
    ledger = [row for row in ledger if row["kind"] in kinds[query.metric]]
    groups = {}
    group_labels = {}
    for row in ledger:
        key = {
            "total": "*", "category": row["category"], "crop": row["crop"],
            "season": f"{row['crop']} / {row['season']}", "month": row["day"][:7],
        }[group_by]
        groups.setdefault(key, []).append(row)
    total = totals(ledger)[measure]
    for key in groups:
        if group_by == "category":
            category = records.db.execute("SELECT name_en,name_te FROM expense_categories WHERE code=?", (key,)).fetchone()
            group_labels[key] = localized(turn, category["name_te"], category["name_en"])
        elif key == "*":
            group_labels[key] = localized(turn, "మొత్తం", "Total")
        else:
            group_labels[key] = key
    rows = [{"label": group_labels[key], "amount_paise": totals(items)[measure]} for key, items in groups.items()]
    rows.sort(key=lambda row: (-row["amount_paise"], row["label"]))
    metric = localized(turn, METRIC_NAMES[query.metric][1], METRIC_NAMES[query.metric][0])
    selected = [row for row in seasons if season_ids is not None and row["id"] in season_ids]
    scope = ", ".join(row["crop"] + " / " + row["name"] for row in selected[:4])
    if query.category:
        scope = (scope + " · " if scope else "") + localized(turn, CATEGORIES_TE[query.category], query.category.value)
    data = {"title": metric, "scope": scope, "total_paise": total, "start_on": start, "end_on": end,
            "rows": rows if not query.top_only or not rows else [row for row in rows if row["amount_paise"] == rows[0]["amount_paise"]],
            "record_count": len(ledger), "previous": None, "provisional": False, "entries": []}
    if query.metric == "expenses" and query.show_entries:
        recent = sorted(ledger, key=lambda row: (row["day"], row["id"]), reverse=True)[:25]
        for item in recent:
            label = localized(turn, item["description_te"], item["description_en"]) or item["description"]
            data["entries"].append({"id": item["id"], "label": label, "crop": item["crop"],
                                    "day": item["day"], "amount_paise": item["amount_paise"]})
    if query.metric == "profit":
        active = service.open_season_ids()
        data["provisional"] = bool(active.intersection(season_ids if season_ids is not None else [row["season_id"] for row in ledger]))
    if not ledger:
        reply = localized(turn, "ఈ వివరాలకు సరిపోయే నమోదులు లేవు.", "There are no records matching this enquiry.")
    elif query.top_only and rows:
        winners = ", ".join(row["label"] for row in data["rows"][:5])
        amount = rupees(rows[0]["amount_paise"])
        reply = localized(turn, f"ఎక్కువ ఖర్చు: {winners}, {amount} రూపాయలు.", f"Highest spending: {winners}, {amount} rupees.")
    else:
        reply = localized(turn, f"{metric}. మొత్తం {rupees(total)} రూపాయలు.", f"{metric}: {rupees(total)} rupees.")
        if query.metric == "profit":
            amount = rupees(abs(total))
            if total < 0:
                reply = localized(turn, f"నమోదైన నష్టం {amount} రూపాయలు.", f"Recorded loss: {amount} rupees.")
            elif total > 0:
                reply = localized(turn, f"నమోదైన లాభం {amount} రూపాయలు.", f"Recorded profit: {amount} rupees.")
            else:
                reply = localized(turn, "నమోదైన అమ్మకాలు, ఖర్చులు సమానం. లాభం లేదా నష్టం లేదు.",
                                  "Booked sales and recorded costs are equal. The recorded result is break-even.")
            if scope:
                reply = f"{scope}. {reply}"
        if group_by != "total":
            reply += " " + ". ".join(f"{row['label']}: {rupees(row['amount_paise'])} "
                                      + localized(turn, "రూపాయలు", "rupees") for row in rows[:5]) + "."
    if start and end:
        reply += localized(turn, f" తేదీలు {start} నుంచి {end} వరకు.", f" From {start} through {end}.")
    if query.comparison:
        if not start or not end or start.year < 2:
            return clarify(localized(turn, "పోల్చడానికి తేదీల కాలాన్ని చెప్పండి.", "Which date period should I compare with its previous period?"))
        try:
            before, through = previous_bounds(start, end, query.period)
        except OverflowError:
            return clarify(localized(turn, "పోలిక కోసం చిన్న కాలాన్ని ఎంచుకోండి.", "Choose a shorter date range to compare."))
        previous = totals(service.ledger(season_ids, before, through, query.category))[measure]
        data["previous"] = {"start_on": before, "end_on": through, "amount_paise": previous}
        reply += localized(turn, f"మునుపటి కాలం మొత్తం {rupees(previous)} రూపాయలు.",
                           f" The previous period totaled {rupees(previous)} rupees.")
    if data["provisional"]:
        reply += localized(turn, " సీజన్ ఇంకా పూర్తికాలేదు. ఇవి ఇప్పటివరకు ఉన్న లెక్కలు.",
                           " An included season is open. These are results to date.")
    return AssistantAnswer(kind="reply", reply=reply, financial=data,
                           next_page="/expenses" if query.metric == "expenses" else "/profitability")


def budget_answer(records, intent, turn):
    seasons = records.seasons()
    matches = mentioned_season_crops(seasons, turn)
    evidence = " ".join([turn.message, *turn.context]).casefold()
    named = [row for row in matches if row["name"].casefold() in evidence]
    matches = named or matches
    if not matches and len(seasons) == 1 and not intent.crop and not intent.season:
        matches = seasons
    if len(matches) != 1:
        return clarify(localized(turn, "ఏ పంట సీజన్‌కు బడ్జెట్?", "Which saved crop season is the budget for?"), "/budget")
    season = matches[0]
    if intent.action == Intent.view_budget:
        total = budget_report(records, season["id"])["total"]
        spent = rupees(total["spent_paise"])
        if total["remaining_paise"] is None:
            reply = localized(turn, f"ఖర్చు {spent} రూపాయలు. మొత్తం బడ్జెట్ లేదు.",
                              f"Recorded spending is {spent} rupees. No total budget is set.")
        else:
            amount = rupees(abs(total["remaining_paise"]))
            reply = localized(turn, f"ఖర్చు {spent} రూపాయలు. {'బడ్జెట్ దాటింది' if total['remaining_paise'] < 0 else 'మిగిలింది'} {amount} రూపాయలు.",
                              f"Recorded spending is {spent} rupees, with {amount} rupees {'over budget' if total['remaining_paise'] < 0 else 'remaining'}.")
        return AssistantAnswer(kind="reply", reply=reply, next_page="/budget")
    cleaned = turn.model_copy(update={"message": amount_text(turn.message, seasons),
                                       "context": [amount_text(msg, seasons) for msg in turn.context]})
    amount = verified_amount(intent, cleaned)
    if not amount or Decimal(amount) > Decimal("100000000") or bool(intent.category) == intent.budget_total:
        return clarify(localized(turn, "మొత్తం బడ్జెట్ లేదా ఖర్చు వర్గం, ఖచ్చితమైన మొత్తం చెప్పండి.",
                                 "Is this a total or category budget? Give the exact amount in rupees."))
    proposal = BudgetProposal(action="set_budget", season_id=season["id"], crop=season["crop"], season=season["name"],
                              limit=BudgetLimit(category=intent.category, amount_paise=int(Decimal(amount) * 100)))
    return store_proposal(records, proposal, localized(turn, "బడ్జెట్ చూసి నిర్ధారించండి.",
                                                       "Review the budget limit before saving."), turn)


def prepare_answer(records: FarmRecords, intent: ExtractedIntent, turn: AssistantTurn) -> AssistantAnswer:
    if intent.action in (Intent.set_budget, Intent.view_budget):
        return budget_answer(records, intent, turn)
    if intent.action == Intent.record_sale:
        return prepare_sale(records, intent, turn)
    if intent.action == Intent.financial_query:
        if not intent.financial_query:
            return clarify(localized(turn, "ఏ పంట, కాలం లేదా ఖర్చు వర్గం చూడాలి?", "Which crop, period or expense category should I check?"))
        return financial_answer(records, intent.financial_query, turn)
    if intent.action == Intent.add_expense:
        return prepare_expense(records, intent, turn)
    if intent.action == Intent.update_farm:
        return prepare_profile(records, intent, turn)
    if intent.action == Intent.total_expenses:
        total = records.summary()["total_paise"]
        return AssistantAnswer(kind="reply", reply=localized(turn, f"మీరు నమోదు చేసిన మొత్తం ఖర్చు {rupees(total)} రూపాయలు.", f"Your total recorded expenses are {rupees(total)} rupees."))
    if intent.action == Intent.crop_expenses:
        rows = records.summary()["by_crop"]
        if intent.crop:
            rows = [row for row in rows if crop_matches(row["label"], intent.crop)]
        if not rows:
            return AssistantAnswer(kind="reply", reply=localized(turn, "ఈ వివరాలకు సరిపోయే ఖర్చులు ఇంకా నమోదు కాలేదు.", "No matching expenses are recorded."), next_page="/expenses")
        if turn.reply_language == "en-IN":
            parts = [f"{row['label']}: {rupees(row['amount_paise'])} rupees" for row in rows[:10]]
            return AssistantAnswer(kind="reply", reply="Recorded expenses by crop. " + ". ".join(parts) + ".", next_page="/expenses")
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
            if turn.reply_language == "en-IN":
                answer.reply = "Please give the acreage, unit, expected yield, selling price, cost per acre, and additional expenses for each crop."
            return answer
        comparison = calculate_comparison(intent.comparison)
        outcomes = []
        for crop in comparison.crops:
            amount = f"{abs(crop.profit_rupees):.2f}"
            outcome = "నష్టం" if crop.profit_rupees < 0 else "లాభం"
            outcomes.append(localized(turn, f"{CROPS_TE[crop.crop.value]} పంటకు అంచనా {outcome} {amount} రూపాయలు.",
                                      f"{crop.crop.value.replace('_', ' ').title()}: estimated {'loss' if crop.profit_rupees < 0 else 'profit'} of {amount} rupees."))
        return AssistantAnswer(
            kind="comparison", reply=localized(turn, "మీ అంచనాల ప్రకారం. ", "Based on your estimates. ") + " ".join(outcomes),
            comparison=comparison, comparison_input=intent.comparison,
            next_page="/profitability",
            sources=[SOURCES["farm_budget"].reference],
        )
    return management_answer(records, intent, turn)


def decide_action(records: FarmRecords, action_id: str, decision: str, language: str = "te-IN",
                  edits: list[ExpenseInput] | None = None) -> AssistantAnswer:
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
        if edits is not None:
            count = len(proposal.items) if isinstance(proposal, ExpenseBatch) else int(isinstance(proposal, ExpenseProposal))
            if len(edits) != count:
                raise RecordConflict("The edited expenses must match the number of proposed entries.")
            items = []
            for expense in edits:
                season = records.season(expense.season_id)
                items.append(ExpenseProposal(action="add_expense", expense=expense, crop=season["crop"], season=season["name"]))
            proposal = items[0] if count == 1 else ExpenseBatch(
                action="expense_batch", items=items,
                total_paise=sum(int(Decimal(item.expense.amount_rupees) * 100) for item in items),
            )
        if isinstance(proposal, ExpenseBatch):
            for item in proposal.items:
                season = records.season(item.expense.season_id)
                if season["crop"] != item.crop or season["name"] != item.season:
                    raise RecordConflict("A crop season changed. Review a new proposal.")
            for item in proposal.items:
                records.save_expense(item.expense)
            amount = rupees(proposal.total_paise)
            receipt = (f"Saved {len(proposal.items)} expenses totaling {amount} rupees."
                       if language == "en-IN" else f"{len(proposal.items)} ఖర్చులు నమోదు చేశాను. మొత్తం {amount} రూపాయలు.")
        elif isinstance(proposal, ExpenseProposal):
            season = records.season(proposal.expense.season_id)
            if season["crop"] != proposal.crop or season["name"] != proposal.season:
                raise RecordConflict("The crop season changed. Review a new proposal.")
            records.save_expense(proposal.expense)
            receipt = (
                f"{proposal.crop} పంటకు {CATEGORIES_TE[proposal.expense.category.value]} ఖర్చు "
                f"{proposal.expense.amount_rupees} రూపాయలు నమోదు చేశాను."
            )
            if language == "en-IN":
                receipt = f"Saved the {proposal.expense.category.value} expense of {proposal.expense.amount_rupees} rupees for {proposal.crop}."
        elif isinstance(proposal, BudgetProposal):
            season = records.season(proposal.season_id)
            if (season["crop"], season["name"]) != (proposal.crop, proposal.season):
                raise RecordConflict("The crop season changed. Review a new budget.")
            set_limit(records, proposal.season_id, proposal.limit)
            receipt = "Budget saved." if language == "en-IN" else "బడ్జెట్ సేవ్ చేశాను."
        elif isinstance(proposal, SaleProposal):
            service = Finance(records)
            current = service.quote(proposal.sale)
            if any(current[key] != getattr(proposal, key) for key in ("crop", "season", "buyer")):
                raise RecordConflict("The crop season or buyer changed. Review a new sale.")
            saved = service.confirm(proposal.sale, action_id)
            amount, pending = rupees(saved["amount_paise"]), rupees(saved["pending_paise"])
            receipt = (f"Saved the sale for {amount} rupees. Pending payment: {pending} rupees." if language == "en-IN"
                       else f"{amount} రూపాయల అమ్మకం నమోదు చేశాను. రావాల్సింది {pending} రూపాయలు.")
        elif isinstance(proposal, (IncomeProposal, ReminderProposal, InventoryProposal)):
            service = FarmManagement(records)
            if isinstance(proposal, IncomeProposal):
                season = records.season(proposal.income.season_id)
                if season["crop"] != proposal.crop or season["name"] != proposal.season:
                    raise RecordConflict("The crop season changed. Review a new proposal.")
                service.save(COLLECTIONS["income"], proposal.income)
                total = rupees(proposal.income.amount_paise)
                te, en = f"{total} రూపాయల ఆదాయం నమోదు చేశాను.", f"Saved income of {total} rupees."
            elif isinstance(proposal, ReminderProposal):
                service.save(COLLECTIONS["reminders"], proposal.reminder)
                te, en = "గుర్తుచూపు సేవ్ చేశాను.", "Saved the reminder."
            else:
                service.save(COLLECTIONS["inventory"], proposal.inventory)
                te, en = "నిల్వ వివరాలు నమోదు చేశాను.", "Saved the inventory item."
            receipt = en if language == "en-IN" else te
        else:
            profile = records.profile()
            current = FarmProfile.model_validate(profile) if profile else None
            if current != proposal.previous:
                raise RecordConflict("The farm profile changed. Review a new proposal.")
            records.save_profile(proposal.updated)
            receipt = "మీ పొలం వివరాలను విజయవంతంగా మార్చాను."
            if language == "en-IN":
                receipt = "Your farm profile was updated."
        status = "confirmed"
    if status == "cancelled" and language == "en-IN":
        receipt = "Cancelled. No records were changed."
    records.db.execute(
        "UPDATE assistant_actions SET state = ?, receipt_te = ?, payload = '{}' WHERE id = ? AND owner = ?",
        (status, receipt, action_id, records.owner),
    )
    return AssistantAnswer(kind=status, reply=receipt)

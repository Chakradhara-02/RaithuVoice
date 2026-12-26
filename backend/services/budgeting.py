import json
from datetime import datetime
from decimal import Decimal
from statistics import median

from backend.models.bookkeeping import BudgetLimit
from backend.models.finance import INDIA_TIME
from backend.services.finance import ratio
from backend.services.sarvam_chat import MODEL
from backend.services.sarvam_client import get_client

INSIGHTS = {
    "overspent": ("Recorded spending has exceeded a plan. Review the category and timing before adjusting the next budget.",
                 "నమోదైన ఖర్చు బడ్జెట్ దాటింది. తదుపరి బడ్జెట్ మార్చే ముందు వర్గం, సమయం పరిశీలించండి."),
    "unusual": ("Spending is higher than comparable recorded months. Check for a bulk purchase, timing difference or missing entries.",
                "పోల్చిన నెలల కంటే ఖర్చు ఎక్కువగా ఉంది. పెద్ద కొనుగోలు, తేదీల తేడా లేదా నమోదు కాని ఖర్చులు ఉన్నాయో చూడండి."),
    "previous": ("Last season gives context. Acreage, crop stage and recording completeness can differ between seasons.",
                 "గత సీజన్‌తో పోలిక ఒక సూచన మాత్రమే. విస్తీర్ణం, పంట దశ, నమోదులు సీజన్‌ల మధ్య మారవచ్చు."),
    "within": ("Recorded spending remains within the plan so far. Future or unrecorded costs can change the result.",
               "ఇప్పటివరకు నమోదైన ఖర్చు బడ్జెట్‌లో ఉంది. తర్వాతి లేదా నమోదు కాని ఖర్చులతో ఫలితం మారవచ్చు."),
    "review": ("Review the recorded expenses and plans as the season progresses. Keep essential inputs appropriate for the crop.",
               "సీజన్ కొనసాగుతున్నప్పుడు ఖర్చులు, బడ్జెట్ పరిశీలించండి. పంటకు అవసరమైన ఇన్‌పుట్లను తగిన విధంగా వాడండి."),
}


def set_limit(records, season_id: int, limit: BudgetLimit):
    records.season(season_id)
    records.db.execute(
        """INSERT INTO season_budget_limits(farm_id,season_id,category,amount_paise) VALUES (?,?,?,?)
           ON CONFLICT(farm_id,season_id,category) DO UPDATE SET amount_paise=excluded.amount_paise""",
        (records._require_farm(), season_id, limit.category or "", limit.amount_paise),
    )


def _budget_row(label, plan, actual):
    return {"category": label, "planned_paise": plan, "spent_paise": actual,
            "remaining_paise": None if plan is None else plan - actual,
            "overspent_paise": 0 if plan is None else max(0, actual - plan)}


def _month_before(value):
    year, month = map(int, value.split("-"))
    return f"{year - 1}-12" if month == 1 else f"{year}-{month - 1:02d}"


def budget_report(records, season_id: int):
    season = records.season(season_id)
    farm = records._require_farm()
    db = records.db
    actual = records.summary(season_id=season_id)
    amounts = {row["label"]: row["amount_paise"] for row in actual["by_category"]}
    limits = dict(db.execute(
        "SELECT category,SUM(amount_paise) FROM budgets WHERE farm_id=? AND season_id=? GROUP BY category",
        (farm, season_id),
    ).fetchall())
    limits.update(dict(db.execute(
        "SELECT category,amount_paise FROM season_budget_limits WHERE farm_id=? AND season_id=?", (farm, season_id),
    ).fetchall()))
    total_limit = limits.pop("", None)
    total = _budget_row(None, total_limit, actual["total_paise"])
    categories = [_budget_row(key, limits.get(key), amounts.get(key, 0)) for key in amounts.keys() | limits.keys()]
    categories.sort(key=lambda row: (-row["spent_paise"], row["category"]))
    months = [dict(row) for row in db.execute(
        """SELECT substr(spent_on,1,7) AS month,SUM(amount_paise) AS amount_paise FROM expenses
           WHERE farm_id=? AND season_id=? GROUP BY month ORDER BY month DESC""", (farm, season_id),
    )]
    previous = db.execute(
        """SELECT id,name,area_hundredths FROM crop_seasons
           WHERE farm_id=? AND crop=? COLLATE NOCASE AND id<? AND completed=1 ORDER BY id DESC LIMIT 1""",
        (farm, season["crop"], season_id),
    ).fetchone()
    area = db.execute("SELECT area_hundredths FROM crop_seasons WHERE farm_id=? AND id=?", (farm, season_id)).fetchone()[0]
    previous_result = None
    if previous:
        previous_spent = records.summary(season_id=previous["id"])["total_paise"]
        previous_result = {"season": previous["name"], "spent_paise": previous_spent,
                           "difference_paise": actual["total_paise"] - previous_spent,
                           "cost_per_acre_rupees": ratio(previous_spent, previous["area_hundredths"])}
    month = datetime.now(INDIA_TIME).date().isoformat()[:7]
    history = [_month_before(month)]
    for _ in range(2):
        history.append(_month_before(history[-1]))
    spend_by_month = {(row["category"], row["month"]): row["amount"] for row in db.execute(
        """SELECT e.category,substr(e.spent_on,1,7) AS month,SUM(e.amount_paise) amount
           FROM expenses e JOIN crop_seasons s ON (e.farm_id,e.season_id)=(s.farm_id,s.id)
           WHERE e.farm_id=? AND s.crop=? COLLATE NOCASE AND e.spent_on>=? AND e.spent_on<?
           GROUP BY e.category,month""", (farm, season["crop"], history[-1] + "-01", month + "-01"),
    )}
    unusual = []
    for row in db.execute(
        """SELECT category,SUM(amount_paise) amount FROM expenses
           WHERE farm_id=? AND season_id=? AND substr(spent_on,1,7)=? GROUP BY category""", (farm, season_id, month),
    ):
        samples = [spend_by_month.get((row["category"], key)) for key in history]
        if all(value is not None for value in samples):
            baseline = median(samples)
            if row["amount"] * 2 > baseline * 3 and row["amount"] - baseline >= 50000:
                unusual.append({"category": row["category"], "spent_paise": row["amount"], "baseline_paise": baseline})
    return {"season": season, "total": total, "categories": categories, "months": months, "previous": previous_result,
            "unusual": unusual, "cost_per_acre_rupees": ratio(actual["total_paise"], area) if months else None}


def budget_explanation(report, language):
    options = ["review"]
    if report["total"]["overspent_paise"] or any(row["overspent_paise"] for row in report["categories"]):
        options.append("overspent")
    elif report["total"]["planned_paise"] is not None:
        options.append("within")
    if report["previous"]:
        options.append("previous")
    if report["unusual"]:
        options.append("unusual")
    tool = "choose_budget_explanations"
    result = get_client().chat.completions_v2(
        model=MODEL, messages=[
            {"role": "system", "content": "Choose up to two informative explanations supported by this recorded season. Never recommend cutting essential inputs. Select only the allowed codes."},
            {"role": "user", "content": json.dumps({**report, "allowed": options}, ensure_ascii=False)},
        ],
        tools=[{"type": "function", "function": {"name": tool, "parameters": {
            "type": "object", "properties": {"codes": {"type": "array", "items": {"enum": options, "type": "string"},
                                                        "maxItems": 2}}, "required": ["codes"],
        }}}],
        tool_choice={"type": "function", "function": {"name": tool}},
        temperature=0, max_tokens=120, stream=False, request_options={"max_retries": 0},
    )
    calls = result.choices[0].message.tool_calls if result.choices else None
    codes = []
    if calls and len(calls) == 1 and calls[0].function.name == tool:
        try:
            candidates = json.loads(calls[0].function.arguments)["codes"]
            if isinstance(candidates, list):
                codes = [code for code in candidates if isinstance(code, str) and code in options]
        except (TypeError, KeyError, ValueError):
            pass
    return " ".join(INSIGHTS[code][language == "te-IN"] for code in list(dict.fromkeys(codes or ["review"]))[:2])

import json
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from backend.models.farm import ExpenseInput
from backend.models.finance import PaymentDraft, SaleDraft, SeasonProduction
from backend.models.management import Buyer, Income, Sale
from backend.services.farm_management import COLLECTIONS, FarmManagement
from backend.services.farm_records import FarmRecords, RecordConflict

METRICS = ("expenses", "sales", "cash", "sale_cash", "pending")


def period_bounds(period: str, today: date) -> tuple[date | None, date | None]:
    month = today.replace(day=1)
    monday = today - timedelta(days=today.weekday())
    yesterday = today - timedelta(days=1)
    return {
        "today": (today, today), "yesterday": (yesterday, yesterday),
        "this_week": (monday, today), "last_week": (monday - timedelta(days=7), monday - timedelta(days=1)),
        "this_month": (month, today), "last_month": ((month - timedelta(days=1)).replace(day=1), month - timedelta(days=1)),
    }.get(period, (None, None))


def previous_bounds(start: date, end: date, period: str):
    previous_end = start - timedelta(days=1)
    if period == "last_month":
        return previous_end.replace(day=1), previous_end
    if period == "this_month":
        return previous_end.replace(day=1), min(previous_end, previous_end.replace(day=1) + (end - start))
    return start - (end - start) - timedelta(days=1), previous_end


def totals(rows: list[dict]) -> dict:
    result = {key + "_paise": sum(row["amount_paise"] for row in rows if row["kind"] == key) for key in METRICS}
    result["profit_paise"] = result["sales_paise"] - result["expenses_paise"]
    result["net_cash_paise"] = result["cash_paise"] - result["expenses_paise"]
    return result


def ratio(numerator: Decimal | int, denominator: Decimal | int | None) -> str | None:
    if not denominator:
        return None
    return format((Decimal(numerator) / denominator).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), "f")


class Finance:
    def __init__(self, records: FarmRecords):
        self.records = records
        self.management = FarmManagement(records)
        self.db = records.db

    def quote(self, draft: SaleDraft) -> dict:
        season = self.records.season(draft.season_id)
        buyer = self.management.get(COLLECTIONS["buyers"], draft.buyer_id)["name"] if draft.buyer_id else draft.buyer_name
        return {"sale": draft.model_dump(mode="json"), "crop": season["crop"], "season": season["name"],
                "buyer": buyer, "amount_paise": draft.amount_paise,
                "pending_paise": draft.amount_paise - draft.received_paise}

    def _once(self, request_id, operation, data, create):
        farm = self.records._require_farm()
        payload = json.dumps(data, sort_keys=True)
        existing = self.db.execute(
            "SELECT operation,payload,receipt FROM financial_confirmations WHERE farm_id=? AND request_id=?",
            (farm, request_id),
        ).fetchone()
        if existing:
            if existing["operation"] != operation or existing["payload"] != payload:
                raise RecordConflict("That confirmation was already used for different details.")
            return json.loads(existing["receipt"])
        receipt = create()
        self.db.execute("INSERT INTO financial_confirmations VALUES (?,?,?,?,?)",
                        (farm, request_id, operation, payload, json.dumps(receipt)))
        return receipt

    def confirm_expense(self, expense: ExpenseInput, request_id: str) -> dict:
        return self._once(request_id, "expense", expense.model_dump(mode="json"),
                          lambda: self.records.save_expense(expense))

    def confirm(self, draft: SaleDraft, request_id: str) -> dict:
        def save():
            quote = self.quote(draft)
            buyer_id = draft.buyer_id
            if buyer_id is None:
                matches = self.buyer_matches(draft.buyer_name)
                if len(matches) > 1:
                    raise RecordConflict("Several buyers use that name. Select the exact buyer.")
                if matches and draft.buyer_contact and matches[0]["contact"] != draft.buyer_contact:
                    raise RecordConflict("A buyer with that name already exists. Select or update the saved buyer.")
                buyer_id = matches[0]["id"] if matches else self.management.save(
                    COLLECTIONS["buyers"], Buyer(name=draft.buyer_name, contact=draft.buyer_contact)
                )["id"]
            sale = self.management.save(COLLECTIONS["sales"], Sale(
                season_id=draft.season_id, buyer_id=buyer_id, sale_on=draft.sale_on, due_on=draft.due_on,
                amount_paise=draft.amount_paise, category="crop_sale",
                description_en=f"{quote['crop']} crop sale", description_te=f"{quote['crop']} పంట అమ్మకం",
            ))
            self.db.execute(
                "UPDATE crop_sales SET quantity_milli=?,unit=?,price_paise=? WHERE farm_id=? AND id=?",
                (int(draft.quantity * 1000), draft.unit, draft.price_paise, sale["farm_id"], sale["id"]),
            )
            if draft.received_paise:
                self._payment(sale, draft.received_paise, draft.sale_on)
            return {**quote, "id": sale["id"], "buyer_id": buyer_id}
        return self._once(request_id, "sale", draft.model_dump(mode="json"), save)

    def buyer_matches(self, name: str):
        return [dict(row) for row in self.db.execute(
            "SELECT * FROM buyers WHERE farm_id=? ORDER BY id", (self.records._farm_id(),)
        ) if row["name"].casefold() == name.casefold()]

    def _payment(self, sale, paise, received):
        return self.management.save(COLLECTIONS["income"], Income(
            season_id=sale["season_id"], amount_paise=paise, received_on=received, sale_id=sale["id"],
            category="sale_payment", description_en="Crop sale payment", description_te="పంట అమ్మకం చెల్లింపు",
        ))

    def payment(self, sale_id: int, draft: PaymentDraft):
        return self._once(draft.request_id, f"payment:{sale_id}", draft.model_dump(mode="json"),
                          lambda: self._payment(self.management.get(COLLECTIONS["sales"], sale_id),
                                                draft.amount_paise, draft.received_on))

    def payments(self, sale_id: int):
        self.management.get(COLLECTIONS["sales"], sale_id)
        return [dict(row) for row in self.db.execute(
            """SELECT id,amount_paise,received_on FROM income
               WHERE farm_id=? AND sale_id=? ORDER BY received_on DESC,id DESC""",
            (self.records._farm_id(), sale_id),
        )]

    def sales(self, limit, offset):
        return [dict(row) for row in self.db.execute(
            """SELECT s.id,s.season_id,s.amount_paise,s.sale_on,s.due_on,s.quantity_milli,s.unit,s.price_paise,
                      b.name AS buyer,b.contact,c.crop,c.name AS season,
                      COALESCE(SUM(i.amount_paise),0) AS paid_paise,
                      s.amount_paise-COALESCE(SUM(i.amount_paise),0) AS pending_paise
               FROM crop_sales s JOIN buyers b ON (b.farm_id,b.id)=(s.farm_id,s.buyer_id)
               JOIN crop_seasons c ON (c.farm_id,c.id)=(s.farm_id,s.season_id)
               LEFT JOIN income i ON (i.farm_id,i.sale_id)=(s.farm_id,s.id)
               WHERE s.farm_id=? GROUP BY s.id ORDER BY s.sale_on DESC,s.id DESC LIMIT ? OFFSET ?""",
            (self.records._farm_id(), limit, offset),
        )]

    def production(self, season_id: int, entry: SeasonProduction):
        self.records.season(season_id)
        self.db.execute(
            "UPDATE crop_seasons SET area_hundredths=?,harvest_milli_kg=?,completed=? WHERE farm_id=? AND id=?",
            (int(entry.area_acres * 100) if entry.area_acres is not None else None,
             int(entry.harvest_kg * 1000) if entry.harvest_kg is not None else None,
             int(entry.completed), self.records._farm_id(), season_id),
        )
        return entry

    def ledger(self, season_ids=None, start=None, end=None, category=None):
        farm = self.records._farm_id()
        sql = """WITH payments AS (
                     SELECT sale_id,SUM(amount_paise) AS paid FROM income WHERE farm_id=? AND sale_id IS NOT NULL
                     GROUP BY sale_id
                 ), ledger AS (
                     SELECT 'expenses' kind,id,season_id,spent_on day,category,amount_paise FROM expenses WHERE farm_id=?
                     UNION ALL SELECT 'sales',id,season_id,sale_on,NULL,amount_paise FROM crop_sales WHERE farm_id=?
                     UNION ALL SELECT 'cash',id,season_id,received_on,NULL,amount_paise FROM income WHERE farm_id=?
                     UNION ALL SELECT 'sale_cash',id,season_id,received_on,NULL,amount_paise FROM income WHERE farm_id=? AND sale_id IS NOT NULL
                     UNION ALL SELECT 'pending',s.id,s.season_id,s.sale_on,NULL,s.amount_paise-COALESCE(p.paid,0)
                     FROM crop_sales s LEFT JOIN payments p ON p.sale_id=s.id WHERE s.farm_id=?
                 )
                 SELECT l.*,c.crop,c.name AS season,e.description,e.description_te,e.description_en
                 FROM ledger l JOIN crop_seasons c ON c.farm_id=? AND c.id=l.season_id
                 LEFT JOIN expenses e ON l.kind='expenses' AND (e.farm_id,e.id)=(c.farm_id,l.id)
                 WHERE 1=1"""
        parameters = [farm] * 7
        if season_ids is not None:
            if not season_ids:
                return []
            sql += " AND l.season_id IN (" + ",".join("?" for _ in season_ids) + ")"
            parameters.extend(season_ids)
        for clause, value in ((" AND l.day>=?", start), (" AND l.day<=?", end), (" AND l.category=?", category)):
            if value is not None:
                sql += clause
                parameters.append(value.isoformat() if isinstance(value, date) else value)
        return [dict(row) for row in self.db.execute(sql, parameters)]

    def open_season_ids(self) -> set[int]:
        return {row[0] for row in self.db.execute(
            "SELECT id FROM crop_seasons WHERE farm_id=? AND completed=0", (self.records._farm_id(),)
        )}

    def actual(self, start: date | None = None, end: date | None = None):
        ledger = self.ledger(start=start, end=end)
        whole_season = start is None and end is None
        open_seasons = self.open_season_ids()

        def summarize(rows):
            return {**totals(rows),
                    "has_profit_records": any(row["kind"] in ("sales", "expenses") for row in rows),
                    "includes_open_season": any(row["season_id"] in open_seasons for row in rows)}

        by_season = {}
        by_month = {}
        by_crop = {}
        for row in ledger:
            by_season.setdefault(row["season_id"], []).append(row)
            by_month.setdefault(row["day"][:7], []).append(row)
            by_crop.setdefault(row["crop"], []).append(row)
        seasons = []
        for row in self.db.execute(
            """SELECT id AS season_id,name AS season,crop,area_hundredths,harvest_milli_kg,completed
               FROM crop_seasons WHERE farm_id=? ORDER BY id DESC""", (self.records._farm_id(),),
        ):
            area = None if row["area_hundredths"] is None else Decimal(row["area_hundredths"]) / 100
            harvest = None if row["harvest_milli_kg"] is None else Decimal(row["harvest_milli_kg"]) / 1000
            entries = by_season.get(row["season_id"], [])
            if not whole_season and not entries:
                continue
            values = summarize(entries)
            cost, profit = values["expenses_paise"], values["profit_paise"]
            use_production = whole_season and values["has_profit_records"]
            cost_per_kg = ratio(Decimal(cost) / 100, harvest) if use_production else None
            cost_per_quintal = ratio(cost, harvest) if use_production else None
            seasons.append({**dict(row), **values, "area_acres": str(area) if area is not None else None,
                            "harvest_kg": str(harvest) if harvest is not None else None,
                            "profit_per_acre_rupees": ratio(Decimal(profit) / 100, area) if use_production else None,
                            "cost_per_kg_rupees": cost_per_kg,
                            "cost_per_quintal_rupees": cost_per_quintal,
                            "break_even_per_kg_rupees": cost_per_kg,
                            "break_even_per_quintal_rupees": cost_per_quintal,
                            "return_percent": ratio(profit * 100, cost)})
        return {"totals": summarize(ledger), "seasons": seasons, "whole_season": whole_season,
                "crops": [{"label": label, **summarize(rows)} for label, rows in sorted(by_crop.items())],
                "months": [{"label": label, **summarize(rows)} for label, rows in sorted(by_month.items(), reverse=True)]}

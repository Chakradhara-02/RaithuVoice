from dataclasses import dataclass

from backend.models import management as models
from backend.models.farm import InputModel
from backend.services.farm_records import FarmRecords, MissingRecord, RecordConflict


@dataclass(frozen=True)
class Collection:
    table: str
    model: type[InputModel]
    financial: bool = False


COLLECTIONS = {
    "plots": Collection("plots", models.Plot),
    "buyers": Collection("buyers", models.Buyer),
    "sales": Collection("crop_sales", models.Sale, True),
    "income": Collection("income", models.Income, True),
    "budgets": Collection("budgets", models.Budget, True),
    "receipts": Collection("receipts", models.Receipt),
    "inventory": Collection("inventory", models.InventoryItem),
    "reminders": Collection("reminders", models.Reminder),
}


class FarmManagement:
    def __init__(self, records: FarmRecords):
        self.records = records
        self.db = records.db

    def list(self, spec: Collection, limit: int, offset: int):
        rows = self.db.execute(
            f"SELECT * FROM {spec.table} WHERE farm_id=? ORDER BY id DESC LIMIT ? OFFSET ?",
            (self.records._farm_id(), limit, offset),
        )
        return [dict(row) for row in rows]

    def get(self, spec: Collection, record_id: int):
        row = self.db.execute(
            f"SELECT * FROM {spec.table} WHERE farm_id=? AND id=?",
            (self.records._farm_id(), record_id),
        ).fetchone()
        if row is None:
            raise MissingRecord("Record not found.")
        return dict(row)

    def save(self, spec: Collection, record: InputModel, record_id: int | None = None):
        farm_id = self.records._require_farm()
        if record_id is not None:
            self.get(spec, record_id)
        if spec.financial:
            self.records.season(record.season_id)
        if isinstance(record, models.Sale):
            self.get(COLLECTIONS["buyers"], record.buyer_id)
            if record_id is not None:
                paid, first_payment = self.payment_total(farm_id, record_id)
                previous = self.get(spec, record_id)
                if previous["quantity_milli"] is not None and record.amount_paise != previous["amount_paise"]:
                    raise RecordConflict("A quantity-based sale must keep its calculated value.")
                if paid > record.amount_paise:
                    raise RecordConflict("Sale amount cannot be lower than payments already received.")
                if paid and (previous["season_id"] != record.season_id or previous["buyer_id"] != record.buyer_id):
                    raise RecordConflict("A sale with payments cannot change its buyer or season.")
                if first_payment and record.sale_on.isoformat() > first_payment:
                    raise RecordConflict("Sale date cannot be after a recorded payment.")
        if isinstance(record, models.Income) and record.sale_id is not None:
            sale = self.get(COLLECTIONS["sales"], record.sale_id)
            if sale["season_id"] != record.season_id or record.received_on.isoformat() < sale["sale_on"]:
                raise RecordConflict("Payment must use the sale's season and cannot precede the sale.")
            paid, _ = self.payment_total(farm_id, record.sale_id, excluding=record_id)
            if paid + record.amount_paise > sale["amount_paise"]:
                raise RecordConflict("Payment exceeds the outstanding balance.")
        if isinstance(record, models.Receipt):
            if record.expense_id is not None:
                self.records.expense(record.expense_id)
            else:
                self.get(COLLECTIONS["income"], record.income_id)

        # Column names come only from the registered Pydantic model, never from request keys.
        fields = record.model_dump(mode="json")
        if record_id is None:
            fields["farm_id"] = farm_id
            if spec.financial:
                fields["farmer_id"] = self.records.owner
            columns = ", ".join(fields)
            placeholders = ", ".join("?" for _ in fields)
            record_id = self.db.execute(
                f"INSERT INTO {spec.table} ({columns}) VALUES ({placeholders}) RETURNING id",
                tuple(fields.values()),
            ).fetchone()[0]
        else:
            assignments = ", ".join(f"{field}=?" for field in fields)
            self.db.execute(
                f"UPDATE {spec.table} SET {assignments} WHERE farm_id=? AND id=?",
                (*fields.values(), farm_id, record_id),
            )
        return self.get(spec, record_id)

    def delete(self, spec: Collection, record_id: int):
        self.get(spec, record_id)
        farm_id = self.records._require_farm()
        if spec.table == "buyers" and self.db.execute(
            "SELECT 1 FROM crop_sales WHERE farm_id=? AND buyer_id=? LIMIT 1", (farm_id, record_id)
        ).fetchone():
            raise RecordConflict("Buyer has crop sales.")
        if spec.table == "crop_sales" and self.payment_total(farm_id, record_id)[0]:
            raise RecordConflict("Remove or unlink payments before deleting the sale.")
        self.db.execute(f"DELETE FROM {spec.table} WHERE farm_id=? AND id=?", (farm_id, record_id))

    def payment_total(self, farm_id: int, sale_id: int, excluding: int | None = None):
        return self.db.execute(
            """SELECT COALESCE(SUM(amount_paise),0), MIN(received_on)
               FROM income WHERE farm_id=? AND sale_id=? AND id IS NOT ?""",
            (farm_id, sale_id, excluding),
        ).fetchone()

    def pending_payments(self):
        return [dict(row) for row in self.db.execute(
            """SELECT s.id AS sale_id, s.buyer_id, b.name AS buyer, s.season_id, s.sale_on, s.due_on,
                      c.crop, c.name AS season,
                      s.amount_paise, COALESCE(SUM(i.amount_paise),0) AS paid_paise,
                      s.amount_paise-COALESCE(SUM(i.amount_paise),0) AS pending_paise
               FROM crop_sales s JOIN buyers b ON (s.farm_id,s.buyer_id)=(b.farm_id,b.id)
               JOIN crop_seasons c ON (s.farm_id,s.season_id)=(c.farm_id,c.id)
               LEFT JOIN income i ON (i.farm_id,i.sale_id)=(s.farm_id,s.id)
               WHERE s.farm_id=? GROUP BY s.id HAVING pending_paise>0
               ORDER BY s.due_on IS NULL, s.due_on, s.id""",
            (self.records._farm_id(),),
        )]

    def financial_report(self):
        farm_id = self.records._farm_id()
        rows = [dict(row) for row in self.db.execute(
            """WITH
               e AS (SELECT season_id,SUM(amount_paise) amount FROM expenses WHERE farm_id=? GROUP BY season_id),
               i AS (SELECT season_id,SUM(amount_paise) amount FROM income WHERE farm_id=? GROUP BY season_id),
               s AS (SELECT season_id,SUM(amount_paise) amount FROM crop_sales WHERE farm_id=? GROUP BY season_id),
               planned AS (
                   SELECT season_id,category,amount_paise FROM season_budget_limits WHERE farm_id=?
                   UNION ALL SELECT b.season_id,b.category,b.amount_paise FROM budgets b WHERE b.farm_id=? AND NOT EXISTS (
                       SELECT 1 FROM season_budget_limits l WHERE (l.farm_id,l.season_id,l.category)=(b.farm_id,b.season_id,b.category)
                   )
               ), b AS (
                   SELECT season_id,COALESCE(MAX(CASE WHEN category='' THEN amount_paise END),SUM(amount_paise)) amount
                   FROM planned GROUP BY season_id
               )
               SELECT c.id AS season_id,c.name AS season,c.crop,
                      COALESCE(e.amount,0) AS expenses_paise, COALESCE(i.amount,0) AS income_paise,
                      COALESCE(s.amount,0) AS sales_paise, COALESCE(b.amount,0) AS budget_paise,
                      COALESCE(i.amount,0)-COALESCE(e.amount,0) AS net_paise
               FROM crop_seasons c
               LEFT JOIN e ON e.season_id=c.id LEFT JOIN i ON i.season_id=c.id
               LEFT JOIN s ON s.season_id=c.id LEFT JOIN b ON b.season_id=c.id
               WHERE c.farm_id=? ORDER BY c.id DESC""",
            (farm_id,) * 6,
        )]
        fields = ("expenses_paise", "income_paise", "sales_paise", "budget_paise", "net_paise")
        return {"seasons": rows, "totals": {key: sum(row[key] for row in rows) for key in fields}}

    def season_plots(self, season_id: int):
        self.records.season(season_id)
        return {"plot_ids": [row[0] for row in self.db.execute(
            "SELECT plot_id FROM season_plots WHERE farm_id=? AND season_id=? ORDER BY plot_id",
            (self.records._farm_id(), season_id),
        )]}

    def save_season_plots(self, season_id: int, plot_ids: list[int]):
        self.records.season(season_id)
        for plot_id in plot_ids:
            self.get(COLLECTIONS["plots"], plot_id)
        farm_id = self.records._require_farm()
        self.db.execute("DELETE FROM season_plots WHERE farm_id=? AND season_id=?", (farm_id, season_id))
        self.db.executemany(
            "INSERT INTO season_plots VALUES (?, ?, ?)",
            [(farm_id, season_id, plot_id) for plot_id in plot_ids],
        )
        return self.season_plots(season_id)

    def language(self) -> dict:
        row = self.db.execute("SELECT language FROM language_preferences WHERE owner=?", (self.records.owner,)).fetchone()
        return {"language": row[0] if row else "te"}

    def save_language(self, language: str) -> dict:
        self.db.execute(
            """INSERT INTO language_preferences VALUES (?, ?)
               ON CONFLICT(owner) DO UPDATE SET language=excluded.language""",
            (self.records.owner, language),
        )
        return self.language()

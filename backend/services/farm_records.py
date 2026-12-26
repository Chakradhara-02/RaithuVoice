import sqlite3
from decimal import Decimal
import re

from backend.models.farm import Category, CropSeason, ExpenseInput, FarmProfile


class MissingRecord(Exception):
    pass


class RecordConflict(Exception):
    pass


class FarmRecords:
    def __init__(self, db: sqlite3.Connection, owner: str):
        self.db = db
        self.owner = owner

    def _farm_id(self) -> int | None:
        row = self.db.execute("SELECT id FROM farms WHERE owner = ?", (self.owner,)).fetchone()
        return row["id"] if row else None

    def _require_farm(self) -> int:
        farm_id = self._farm_id()
        if farm_id is None:
            raise MissingRecord("Save your farm profile first.")
        return farm_id

    def profile(self):
        row = self.db.execute(
            """SELECT farms.id, farmers.name, farmers.district, farms.area_acres,
                      farms.soil_type, farms.irrigation_type
               FROM farms JOIN farmers USING (owner) WHERE farms.owner = ?""",
            (self.owner,),
        ).fetchone()
        if row is None:
            return None
        profile = dict(row)
        crops = self.db.execute(
            "SELECT name FROM farm_crops WHERE farm_id = ? ORDER BY name", (profile.pop("id"),)
        )
        return {**profile, "crops": [crop["name"] for crop in crops]}

    def save_profile(self, profile: FarmProfile):
        self.db.execute(
            """INSERT INTO farmers(owner, name, district) VALUES (?, ?, ?)
               ON CONFLICT(owner) DO UPDATE SET name = excluded.name, district = excluded.district""",
            (self.owner, profile.name, profile.district),
        )
        farm_id = self.db.execute(
            """INSERT INTO farms(owner, area_acres, soil_type, irrigation_type) VALUES (?, ?, ?, ?)
               ON CONFLICT(owner) DO UPDATE SET area_acres = excluded.area_acres,
                   soil_type = excluded.soil_type, irrigation_type = excluded.irrigation_type
               RETURNING id""",
            (self.owner, format(profile.area_acres, "f"), profile.soil_type, profile.irrigation_type),
        ).fetchone()["id"]
        self.db.execute("DELETE FROM farm_crops WHERE farm_id = ?", (farm_id,))
        self.db.executemany(
            "INSERT INTO farm_crops(farm_id, name) VALUES (?, ?)",
            ((farm_id, crop) for crop in profile.crops),
        )
        return self.profile()

    def delete_profile(self):
        if not self.db.execute("DELETE FROM farmers WHERE owner = ?", (self.owner,)).rowcount:
            raise MissingRecord("Farm profile not found.")

    def seasons(self):
        return [dict(row) for row in self.db.execute(
            "SELECT id, name, crop FROM crop_seasons WHERE farm_id = ? ORDER BY id DESC",
            (self._farm_id(),),
        )]

    def season(self, season_id: int):
        row = self.db.execute(
            "SELECT id, name, crop FROM crop_seasons WHERE farm_id = ? AND id = ?",
            (self._farm_id(), season_id),
        ).fetchone()
        if not row:
            raise MissingRecord("Crop season not found.")
        return dict(row)

    def save_season(self, season: CropSeason, season_id: int | None = None):
        farm_id = self._require_farm()
        try:
            if season_id is None:
                season_id = self.db.execute(
                    "INSERT INTO crop_seasons(farm_id, name, crop) VALUES (?, ?, ?) RETURNING id",
                    (farm_id, season.name, season.crop),
                ).fetchone()["id"]
            else:
                updated = self.db.execute(
                    "UPDATE crop_seasons SET name = ?, crop = ? WHERE farm_id = ? AND id = ?",
                    (season.name, season.crop, farm_id, season_id),
                )
                if not updated.rowcount:
                    raise MissingRecord("Crop season not found.")
        except sqlite3.IntegrityError as error:
            if error.sqlite_errorcode != sqlite3.SQLITE_CONSTRAINT_UNIQUE:
                raise
            raise RecordConflict("This crop already has a season with that name.") from None
        return self.season(season_id)

    def delete_season(self, season_id: int):
        self.season(season_id)
        farm_id = self._farm_id()
        for table in ("expenses", "income", "crop_sales", "budgets"):
            if self.db.execute(
                f"SELECT 1 FROM {table} WHERE farm_id = ? AND season_id = ? LIMIT 1",
                (farm_id, season_id),
            ).fetchone():
                raise RecordConflict("Move or delete the season's financial records before deleting it.")
        self.db.execute("DELETE FROM crop_seasons WHERE farm_id = ? AND id = ?", (farm_id, season_id))

    def _expense_filter(self, season_id=None, category=None, crop=None):
        conditions = ["e.farm_id = ?"]
        values = [self._farm_id()]
        for field, value in (("e.season_id", season_id), ("e.category", category), ("s.crop", crop)):
            if value is not None:
                conditions.append(f"{field} = ?")
                values.append(value)
        return " AND ".join(conditions), values

    def _expense_rows(self, *, season_id=None, category=None, crop=None, expense_id=None):
        where, values = self._expense_filter(season_id, category, crop)
        if expense_id is not None:
            where += " AND e.id = ?"
            values.append(expense_id)
        return self.db.execute(
            f"""SELECT e.id, e.description, e.category, e.amount_paise, e.spent_on,
                       e.farmer_id, e.description_te, e.description_en, e.created_at, e.creation_time_inferred,
                       e.season_id, s.crop, s.name AS season, a.scan_id AS receipt_scan_id
                FROM expenses e JOIN crop_seasons s ON (e.farm_id, e.season_id) = (s.farm_id, s.id)
                LEFT JOIN scan_expenses a ON (a.farm_id,a.expense_id)=(e.farm_id,e.id)
                WHERE {where} ORDER BY e.spent_on DESC, e.id DESC""",
            values,
        )

    def expenses(self, **filters):
        return [dict(row) for row in self._expense_rows(**filters)]

    def expense(self, expense_id: int):
        row = self._expense_rows(expense_id=expense_id).fetchone()
        if not row:
            raise MissingRecord("Expense not found.")
        return dict(row)

    def save_expense(self, expense: ExpenseInput, expense_id: int | None = None):
        previous = self.expense(expense_id) if expense_id is not None else None
        self.season(expense.season_id)
        farm_id = self._require_farm()
        telugu = bool(re.search(r"[\u0c00-\u0c7f]", expense.description))
        unchanged = previous if previous and previous["description"] == expense.description else {}
        description_te = expense.description_te or unchanged.get("description_te") or (expense.description if telugu else "")
        description_en = expense.description_en or unchanged.get("description_en") or (expense.description if not telugu else "")
        if not (description_te and description_en):
            labels = self.db.execute(
                "SELECT name_te, name_en FROM expense_categories WHERE code = ?", (expense.category.value,)
            ).fetchone()
            description_te = description_te or labels["name_te"]
            description_en = description_en or labels["name_en"]
        values = (
            expense.season_id, expense.description, expense.category.value,
            int(Decimal(expense.amount_rupees) * 100), expense.spent_on.isoformat(),
            description_te, description_en,
        )
        if expense_id is None:
            expense_id = self.db.execute(
                """INSERT INTO expenses (season_id, description, category, amount_paise, spent_on,
                                         description_te, description_en, farm_id, farmer_id)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id""",
                (*values, farm_id, self.owner),
            ).fetchone()["id"]
        else:
            self.db.execute(
                """UPDATE expenses SET season_id = ?, description = ?, category = ?, amount_paise = ?,
                       spent_on = ?, description_te = ?, description_en = ? WHERE farm_id = ? AND id = ?""",
                (*values, farm_id, expense_id),
            )
        return self.expense(expense_id)

    def delete_expense(self, expense_id: int):
        if not self.db.execute(
            "DELETE FROM expenses WHERE farm_id = ? AND id = ?", (self._farm_id(), expense_id)
        ).rowcount:
            raise MissingRecord("Expense not found.")

    def summary(self, *, season_id: int | None = None, category: Category | None = None, crop: str | None = None):
        where, values = self._expense_filter(season_id, category, crop)
        source = f"""FROM expenses e JOIN crop_seasons s
                     ON (e.farm_id, e.season_id) = (s.farm_id, s.id)
                     WHERE {where}"""
        return {
            "total_paise": self.db.execute(
                f"SELECT COALESCE(SUM(e.amount_paise), 0) {source}", values
            ).fetchone()[0],
            "by_crop": [dict(row) for row in self.db.execute(
                f"SELECT MIN(s.crop) AS label, SUM(e.amount_paise) AS amount_paise {source} GROUP BY s.crop ORDER BY label",
                values,
            )],
            "by_category": [dict(row) for row in self.db.execute(
                f"SELECT e.category AS label, SUM(e.amount_paise) AS amount_paise {source} GROUP BY e.category ORDER BY label",
                values,
            )],
            "by_season": [dict(row) for row in self.db.execute(
                f"""SELECT s.id AS season_id, s.name AS label, s.crop, SUM(e.amount_paise) AS amount_paise
                    {source} GROUP BY s.id ORDER BY s.id DESC""",
                values,
            )],
        }

import os
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.database import SCHEMA, connect, initialize_database
from backend.main import app

BASE = "/api/farm"
PROFILE = dict(name="Test farmer", district="Test district", area_acres="3",
               soil_type="Red loam", irrigation_type="Rainfed", crops=["Groundnut"])
DAY = "2025-06-15"


class ManagementTests(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(TemporaryDirectory())
        self.path = Path(tmp) / "farm.sqlite3"
        self.enterContext(patch.dict(os.environ, {"RAITHUVOICE_DB_PATH": str(self.path)}))

    def post(self, client, resource, payload):
        result = client.post(f"{BASE}/{resource}", json=payload)
        self.assertEqual(result.status_code, 201, result.text)
        return result.json()

    def sale(self, client, payload):
        result = self.post(client, "sales", {"confirmed": True, "request_id": uuid4().hex, "sale": {
            "season_id": payload["season_id"], "buyer_id": payload["buyer_id"], "sale_on": payload["sale_on"],
            "quantity": "1", "unit": "quintal", "price_paise": payload["amount_paise"],
        }})
        return client.get(f"{BASE}/sales/{result['id']}").json()

    def payment(self, client, payload, status=201):
        response = client.post(f"{BASE}/sales/{payload['sale_id']}/payments", json={
            "confirmed": True, "request_id": uuid4().hex,
            "received_on": payload["received_on"], "amount_paise": payload["amount_paise"],
        })
        self.assertEqual(response.status_code, status, response.text)
        return response.json()

    def setup_farm(self, client):
        client.post(f"{BASE}/session").raise_for_status()
        client.put(f"{BASE}/profile", json=PROFILE).raise_for_status()
        return self.post(client, "seasons", {"name": "Test season", "crop": "Groundnut"})["id"]

    def test_all_collections_create_view_update_delete_and_isolate(self):
        with TestClient(app) as client, TestClient(app) as other:
            season = self.setup_farm(client)
            self.setup_farm(other)
            financial = dict(season_id=season, category="other", amount_paise=1050,
                             description_te="పరీక్ష", description_en="Test")
            buyer = self.post(client, "buyers", {"name": "Test buyer"})
            income = self.post(client, "income", {**financial, "received_on": DAY})
            examples = [
                ("plots", {"name": "Test plot", "area_hundredths": 125}, {"area_hundredths": 150}),
                ("buyers", {"name": "Another test buyer"}, {"contact": "Test contact"}),
                ("sales", {**financial, "buyer_id": buyer["id"], "sale_on": DAY}, {"due_on": DAY}),
                ("income", {**financial, "received_on": DAY}, {"amount_paise": 2500}),
                ("budgets", {**financial, "planned_on": DAY}, {"category": "seeds"}),
                ("receipts", {"reference": "Ledger reference", "issued_on": DAY, "income_id": income["id"]}, {"reference": "Correction"}),
                ("inventory", {"name": "Seed", "unit": "kg", "quantity_milli": 1250}, {"quantity_milli": 0}),
                ("reminders", {"title": "Check field", "due_on": DAY}, {"completed": True}),
            ]
            for resource, payload, changes in examples:
                with self.subTest(resource=resource):
                    created = self.sale(client, payload) if resource == "sales" else self.post(client, resource, payload)
                    url = f"{BASE}/{resource}/{created['id']}"
                    self.assertEqual(client.get(url).json(), created)
                    self.assertIn(created, client.get(f"{BASE}/{resource}?limit=20").json())
                    self.assertEqual(other.get(url).status_code, 404)
                    self.assertEqual(other.put(url, json=payload).status_code, 404)
                    self.assertEqual(other.delete(url).status_code, 404)
                    changed = client.put(url, json={**payload, **changes})
                    self.assertEqual(changed.status_code, 200, changed.text)
                    for key, value in changes.items():
                        self.assertEqual(changed.json()[key], value)
                    if "amount_paise" in created:
                        self.assertEqual(changed.json()["created_at"], created["created_at"])
                        self.assertEqual(len(created["farmer_id"]), 64)
                    self.assertEqual(client.delete(url).status_code, 204)
                    self.assertEqual(client.get(url).status_code, 404)

    def test_payments_balances_and_relationship_validation(self):
        with TestClient(app) as client, TestClient(app) as other:
            season = self.setup_farm(client)
            self.setup_farm(other)
            buyer = self.post(client, "buyers", {"name":"Buyer"})
            financial = dict(season_id=season, category="crop", amount_paise=10000,
                             description_te="అమ్మకం", description_en="Sale")
            sale_data = {**financial, "buyer_id": buyer["id"], "sale_on": DAY}
            sale = self.sale(client, sale_data)
            payment = {**financial, "sale_id": sale["id"], "amount_paise": 2001, "received_on": DAY}
            payment_row = self.payment(client, payment)
            def balance():
                return client.get(f"{BASE}/pending-payments").json()
            self.assertEqual(balance()[0]["pending_paise"], 7999)
            self.assertEqual(other.get(f"{BASE}/pending-payments").json(), [])
            self.payment(other, payment, 404)
            self.payment(client, {**payment, "amount_paise": 8000}, 409)
            self.payment(client, {**payment, "amount_paise": 1.5}, 422)
            self.assertEqual(client.post(f"{BASE}/income", json={**payment, "description_te": ""}).status_code, 422)
            self.assertEqual(client.put(f"{BASE}/sales/{sale['id']}", json={**sale_data, "amount_paise": 2000}).status_code, 409)
            self.assertEqual(client.delete(f"{BASE}/buyers/{buyer['id']}").status_code, 409)
            self.assertEqual(client.delete(f"{BASE}/seasons/{season}").status_code, 409)
            self.assertEqual(client.delete(f"{BASE}/sales/{sale['id']}").status_code, 409)
            self.payment(client, {**payment, "amount_paise": 7999})
            self.assertEqual(balance(), [])
            self.assertEqual(client.delete(f"{BASE}/income/{payment_row['id']}").status_code, 204)
            self.assertEqual(balance()[0]["pending_paise"], 2001)
            # Profile deletion still cascades all owned farm data.
            self.assertEqual(client.delete(f"{BASE}/profile").status_code, 204)
            self.assertEqual(balance(), [])

    def test_plot_assignment_language_and_expense_receipt(self):
        with TestClient(app) as client, TestClient(app) as other:
            season = self.setup_farm(client)
            self.setup_farm(other)
            plot = self.post(client, "plots", {"name": "A", "area_hundredths": 100})
            foreign_plot = self.post(other, "plots", {"name": "B", "area_hundredths": 100})
            path = f"{BASE}/seasons/{season}/plots"
            self.assertEqual(client.put(path, json={"plot_ids": [plot["id"]]}).status_code, 200)
            self.assertEqual(client.put(path, json={"plot_ids": [foreign_plot["id"]]}).status_code, 404)
            self.assertEqual(client.get(path).json(), {"plot_ids": [plot["id"]]})
            self.assertEqual(client.delete(f"{BASE}/plots/{plot['id']}").status_code, 204)
            self.assertEqual(client.get(path).json(), {"plot_ids": []})
            self.assertEqual(client.get(f"{BASE}/language-preference").json(), {"language": "te"})
            self.assertEqual(client.put(f"{BASE}/language-preference", json={"language": "en"}).status_code, 200)
            self.assertEqual(client.get(f"{BASE}/language-preference").json(), {"language":"en"})
            self.assertEqual(other.get(f"{BASE}/language-preference").json(), {"language":"te"})
            self.assertEqual(client.put(f"{BASE}/language-preference", json={"language": "fr"}).status_code, 422)
            self.assertEqual(len(client.get(f"{BASE}/expense-categories").json()), 12)
            expense = self.post(client, "expenses", dict(
                season_id=season, description="Seed", description_te="విత్తనం", description_en="Seed",
                category="seeds", amount_rupees="0.01", spent_on=DAY,
            ))
            receipt = self.post(client, "receipts", {"reference": "Seed bill", "issued_on": DAY, "expense_id": expense["id"]})
            self.assertEqual(expense["amount_paise"], 1)
            self.assertEqual(expense["description_te"], "విత్తనం")
            self.assertEqual(client.delete(f"{BASE}/expenses/{expense['id']}").status_code, 204)
            self.assertEqual(client.get(f"{BASE}/receipts/{receipt['id']}").status_code, 404)

    def test_financial_report_separates_receivables_from_cash(self):
        with TestClient(app) as client, TestClient(app) as other:
            season = self.setup_farm(client)
            self.setup_farm(other)
            buyer = self.post(client, "buyers", {"name": "Buyer"})
            fields = dict(season_id=season, category="other", description_te="పరీక్ష", description_en="Test")
            sale = self.sale(client, {**fields, "amount_paise": 70001, "buyer_id": buyer["id"], "sale_on": DAY})
            self.payment(client, {**fields, "amount_paise": 30001, "received_on": DAY, "sale_id": sale["id"]})
            self.post(client, "income", {**fields, "amount_paise": 500, "received_on": DAY})
            self.post(client, "budgets", {**fields, "amount_paise": 90000, "planned_on": DAY})
            self.post(client, "expenses", dict(season_id=season, category="seeds", description="Seed",
                                               amount_rupees="420.02", spent_on=DAY))
            report = "/api/v1/farm/reports/financial"
            result = client.get(report).json()
            expected = dict(sales_paise=70001, income_paise=30501, expenses_paise=42002,
                            budget_paise=90000, net_paise=-11501)
            self.assertEqual(result["totals"], expected)
            self.assertEqual({key: result["seasons"][0][key] for key in expected}, expected)
            self.assertEqual(other.get(report).json()["totals"], dict.fromkeys(expected, 0))

    def test_legacy_data_survives_and_migration_is_idempotent(self):
        with closing(sqlite3.connect(self.path)) as old:
            old.executescript(SCHEMA)
            old.executescript("""
                INSERT INTO workspaces VALUES ('owner');
                INSERT INTO farmers VALUES ('owner','Test','Test district');
                INSERT INTO farms VALUES (7,'owner','2','soil','rainfed');
                INSERT INTO farm_crops VALUES (7,'Groundnut');
                INSERT INTO crop_seasons VALUES (9,7,'Test season','Groundnut');
                INSERT INTO expenses VALUES (15,7,9,'విత్తనం','seeds',101,'2026-12-25');
                INSERT INTO expenses VALUES (25,7,9,'Deleted','seeds',1,'2026-12-25');
                DELETE FROM expenses WHERE id=25;
                INSERT INTO assistant_actions VALUES ('draft','owner','add_expense','{}','pending',99,NULL);
            """)
        initialize_database()
        initialize_database()
        with closing(connect()) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 6)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            expense = db.execute("SELECT * FROM expenses").fetchone()
            self.assertEqual((expense["id"], expense["farmer_id"], expense["season_id"], expense["amount_paise"]), (15,"owner",9,101))
            self.assertEqual((expense["description_te"], expense["description_en"]), ("విత్తనం", ""))
            self.assertEqual(expense["creation_time_inferred"], 1)
            self.assertEqual(db.execute("SELECT seq FROM sqlite_sequence WHERE name='expenses'").fetchone()[0], 25)
            self.assertEqual(db.execute("SELECT id FROM assistant_actions").fetchone()[0], "draft")

    def test_failed_migration_rolls_back(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript(SCHEMA)
        with patch("backend.database.MIGRATION", "CREATE TABLE trial(id INTEGER);\nINVALID SQL;\n"):
            with self.assertRaises(sqlite3.OperationalError):
                initialize_database()
        with closing(connect()) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 0)
            self.assertIsNone(db.execute("SELECT name FROM sqlite_master WHERE name='trial'").fetchone())

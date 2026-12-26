import os
import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app
from backend.models.assistant import ExtractedIntent
from backend.models.finance import INDIA_TIME
from backend.services.receipt_scanning import normalize_result

BASE = "/api/v1/farm"
PDF = b"%PDF-1.4\nfixture\n%%EOF\n"
PROFILE = dict(name="Fixture", district="Anantapur", area_acres="2", soil_type="Loam",
               irrigation_type="Rainfed", crops=["Groundnut"])


class BookkeepingTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"RAITHUVOICE_LOCAL_AI": "1", "RAITHUVOICE_DB_PATH": str(Path(temp) / "book.sqlite3")}))
        self.client = self.enterContext(TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)))
        self.client.post("/api/farm/session").raise_for_status()
        self.client.put(BASE + "/profile", json=PROFILE).raise_for_status()
        self.season = self.make_season("Kharif")
        self.start = self.enterContext(patch("backend.routes.bookkeeping.submit_document", return_value="test-job"))
        self.result = self.enterContext(patch("backend.routes.bookkeeping.document_result"))

    def make_season(self, name):
        return self.client.post(BASE + "/seasons", json={"crop": "Groundnut", "name": name}).raise_for_status().json()["id"]

    def expense(self, season, amount, day):
        return self.client.post(BASE + "/expenses", json={
            "season_id": season, "description": "Urea", "category": "fertilizer", "amount_rupees": amount, "spent_on": day,
        }).raise_for_status().json()

    def scan(self, content=PDF):
        response = self.client.post(BASE + "/receipt-scans", data={"language": "en-IN"},
                                    files={"file": ("receipt.pdf", content, "application/pdf")})
        return response

    def confirmation(self):
        return {"confirmed": True, "season_id": self.season, "shop": "Farm shop", "invoice_number": "A123",
                "purchase_date": "2025-06-10", "discount_paise": 5000, "tax_paise": 2500,
                "adjustments_included": False, "bill_total_paise": 52500,
                "items": [
                    {"product": "Seed", "category": "seeds", "description_en": "Seed", "description_te": "విత్తనాలు",
                     "total_paise": 30000, "quantity": "2", "unit_price_paise": 15000},
                    {"product": "Urea", "category": "fertilizer", "description_en": "Urea", "description_te": "యూరియా",
                     "total_paise": 25000},
                ]}

    def test_scan_reconciles_once_and_attachment_requires_ownership(self):
        scan = self.scan().raise_for_status().json()
        path = BASE + "/receipt-scans/" + scan["id"]
        self.assertEqual(self.scan().raise_for_status().json(), scan)
        self.assertEqual(self.start.call_count, 1)
        self.assertEqual(self.client.post(path + "/confirm", json=self.confirmation()).status_code, 409)
        self.result.return_value = None
        self.assertEqual(self.client.get(path).json()["state"], "scanning")
        self.result.return_value = normalize_result({"currency": "INR", "items": [{"product": "Urea"}]}, {})
        self.assertIn("items.0.product", self.client.get(path).json()["uncertain"])
        wrong = {**self.confirmation(), "bill_total_paise": 52600}
        self.assertEqual(self.client.post(path + "/confirm", json=wrong).status_code, 422)
        self.assertEqual(self.client.get(BASE + "/expenses").json(), [])
        saved = self.client.post(path + "/confirm", json=self.confirmation()).raise_for_status().json()
        self.assertEqual(self.client.post(path + "/confirm", json=self.confirmation()).json(), saved)
        expenses = self.client.get(BASE + "/expenses").json()
        self.assertEqual(len(expenses), 2)
        self.assertEqual(sum(expense["amount_paise"] for expense in expenses), 52500)
        self.assertEqual({item["receipt_scan_id"] for item in expenses}, {scan["id"]})
        attachment = self.client.get(path + "/attachment")
        self.assertEqual(attachment.content, PDF)
        self.assertIn("no-store", attachment.headers["Cache-Control"])
        self.assertIn("attachment", attachment.headers["Content-Disposition"])
        with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as other:
            other.post("/api/farm/session")
            self.assertEqual(other.get(path + "/attachment").status_code, 404)
        different = self.scan(PDF.replace(b"fixture", b"another photo")).raise_for_status().json()
        other_path = BASE + "/receipt-scans/" + different["id"]
        self.client.get(other_path).raise_for_status()
        self.assertEqual(self.client.post(other_path + "/confirm", json=self.confirmation()).status_code, 409)
        self.assertEqual(self.client.delete(other_path).status_code, 204)

    def test_file_and_unreadable_result(self):
        self.assertEqual(self.scan(b"not a PDF").status_code, 415)
        self.result.return_value = normalize_result({}, {}, unreadable=True)
        scan = self.scan().raise_for_status().json()
        data = self.client.get(BASE + "/receipt-scans/" + scan["id"]).json()
        self.assertTrue(data["unreadable"])
        self.assertEqual(data["draft"]["items"], [])
        self.assertEqual(self.client.get(BASE + "/expenses").json(), [])

    def test_budgets_alerts_trends_and_previous_completed_season(self):
        now = datetime(2025, 8, 20, tzinfo=INDIA_TIME)
        other = self.make_season("New season")
        self.client.put(f"{BASE}/seasons/{self.season}/production", json={"area_acres": "2", "completed": True}).raise_for_status()
        self.client.put(f"{BASE}/seasons/{other}/production", json={"area_acres": "2"}).raise_for_status()
        for month in ("05", "06", "07"):
            self.expense(self.season, "500", f"2025-{month}-01")
        self.expense(other, "1200", "2025-08-01")
        path = f"{BASE}/seasons/{other}/budget"
        self.client.put(path, json={"amount_paise": 100000}).raise_for_status()
        with patch("backend.services.budgeting.datetime") as clock:
            clock.now.return_value = now
            report = self.client.put(path, json={"category": "fertilizer", "amount_paise": 80000}).raise_for_status().json()
        self.assertEqual(report["total"]["remaining_paise"], -20000)
        self.assertEqual(report["categories"][0]["overspent_paise"], 40000)
        self.assertEqual(report["months"], [{"month": "2025-08", "amount_paise": 120000}])
        self.assertEqual(report["unusual"], [{"category": "fertilizer", "spent_paise": 120000, "baseline_paise": 50000}])
        self.assertEqual(report["previous"]["difference_paise"], -30000)
        self.assertEqual(report["cost_per_acre_rupees"], "600.00")

    def test_voice_budget_preview_does_not_write(self):
        path = f"{BASE}/seasons/{self.season}/budget"
        intent = ExtractedIntent(action="set_budget", budget_total=True, amount_rupees="5000", amount_evidence="₹5000")
        with patch("backend.routes.assistant.extract_intent", return_value=intent), patch(
            "backend.routes.assistant.speech_audio", return_value=b"test wav",
        ):
            turn = self.client.post(BASE + "/assistant/turn", json={"message": "Groundnut total budget ₹5000", "reply_language": "en-IN"}).json()
            self.assertEqual(turn["kind"], "proposal", turn)
            self.assertIsNone(self.client.get(path).json()["total"]["planned_paise"])
            action = turn["action"]["id"]
            decision = self.client.post(BASE + f"/assistant/actions/{action}/decision", json={"decision": "confirm"})
            self.assertEqual(decision.json()["kind"], "confirmed")
        self.assertEqual(self.client.get(path).json()["total"]["planned_paise"], 500000)

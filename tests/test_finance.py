import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.main import app
from backend.models.assistant import ExtractedIntent
from backend.models.finance import FinancialQuery
from backend.services.finance import period_bounds, previous_bounds

BASE = "/api/v1/farm"
PROFILE = dict(name="Fixture", district="Anantapur", area_acres="4",
               soil_type="Loam", irrigation_type="Rainfed", crops=["Groundnut", "Millets"])


class FinanceTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"RAITHUVOICE_LOCAL_AI": "1", "RAITHUVOICE_DB_PATH": str(Path(temp) / "test.sqlite3")}))
        self.client = self.enterContext(TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)))
        self.client.post("/api/farm/session").raise_for_status()
        self.client.put(BASE + "/profile", json=PROFILE).raise_for_status()
        self.season = self.create_season("Groundnut", "Kharif")
        self.draft = dict(season_id=self.season, buyer_name="Ravi", buyer_contact="Buyer contact",
                          sale_on="2025-06-10", quantity="10", unit="quintal", price_paise=600000,
                          received_paise=1000000)
        self.extract = self.enterContext(patch("backend.routes.assistant.extract_intent"))
        self.enterContext(patch("backend.routes.assistant.speech_audio", return_value=b"speech test fixture"))

    def create_season(self, crop, name):
        return self.client.post(BASE + "/seasons", json={"crop": crop, "name": name}).raise_for_status().json()["id"]

    def expense(self, day, amount, category="fertilizer", season=None):
        return self.client.post(BASE + "/expenses", json=dict(
            spent_on=day, amount_rupees=amount, category=category, description="Test purchase",
            season_id=season or self.season)).raise_for_status().json()

    def sale(self, **changes):
        return self.client.post(BASE + "/sales/confirm", json=dict(
            confirmed=True, request_id=uuid4().hex, sale={**self.draft, **changes})).raise_for_status().json()

    def turn(self, message, intent, context=None):
        self.extract.return_value = ExtractedIntent.model_validate(intent)
        return self.client.post(BASE + "/assistant/turn", json=dict(
            message=message, context=context or [], request_id=uuid4().hex)).raise_for_status().json()

    def query(self, message, **filters):
        return self.turn(message, {"action": "financial_query", "financial_query": {"metric": "expenses", **filters}})

    def test_quote_and_concurrent_sale_confirmation_then_partial_and_full_payments(self):
        quote = self.client.post(BASE + "/sales/quote", json=self.draft).raise_for_status().json()
        self.assertEqual(quote["amount_paise"], 6000000)
        self.assertEqual(quote["pending_paise"], 5000000)
        self.assertEqual(self.client.get(BASE + "/sales-ledger").json(), [])
        body = dict(confirmed=True, request_id=uuid4().hex, sale=self.draft)
        self.assertEqual(self.client.post(BASE + "/sales", json={**body, "confirmed": False}).status_code, 422)
        self.assertEqual(self.client.post(BASE + "/sales", json=self.draft).status_code, 422)
        with ThreadPoolExecutor(max_workers=2) as pool:
            sales = list(pool.map(lambda _: self.client.post(BASE + "/sales", json=body).raise_for_status().json(), range(2)))
        self.assertEqual(sales[0], sales[1])
        self.assertEqual(len(self.client.get(BASE + "/sales-ledger").json()), 1)
        conflict = {**body, "sale": {**self.draft, "quantity": "11"}}
        self.assertEqual(self.client.post(BASE + "/sales/confirm", json=conflict).status_code, 409)
        sale = sales[0]
        url = f"{BASE}/sales/{sale['id']}/payments"
        payment = dict(request_id=uuid4().hex, confirmed=True, amount_paise=2000000, received_on="2025-06-12")
        saved = self.client.post(url, json=payment).raise_for_status().json()
        self.assertEqual(self.client.post(url, json=payment).raise_for_status().json(), saved)
        self.assertEqual(self.client.post(url, json={**payment, "request_id": uuid4().hex,
                                                     "amount_paise": 3000001}).status_code, 409)
        self.client.post(url, json={**payment, "request_id": uuid4().hex, "amount_paise": 3000000}).raise_for_status()
        self.assertEqual([row["amount_paise"] for row in self.client.get(url).json()],
                         [3000000, 2000000, 1000000])
        self.assertEqual(self.client.get(BASE + "/pending-payments").json(), [])
        with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as outsider:
            outsider.post("/api/farm/session").raise_for_status()
            self.assertEqual(outsider.get(url).status_code, 404)
            self.assertEqual(outsider.get(BASE + "/reports/actual").json()["seasons"], [])

    def test_exact_money_and_actual_metrics_without_sold_quantity_as_harvest(self):
        self.sale(quantity="0.334", unit="tonne", price_paise=10001, received_paise=0)
        first = self.client.get(BASE + "/sales-ledger").json()[0]
        self.assertEqual(first["amount_paise"], 3340)
        self.assertEqual(first["quantity_milli"], 334)
        self.sale()
        self.expense("2025-06-07", "20000")
        report = self.client.get(BASE + "/reports/actual").json()
        amounts = report["totals"]
        self.assertEqual(amounts["sales_paise"], 6003340)
        self.assertEqual(amounts["expenses_paise"], 2000000)
        self.assertEqual(amounts["sale_cash_paise"], 1000000)
        self.assertEqual(amounts["pending_paise"], 5003340)
        self.assertEqual(amounts["profit_paise"], 4003340)
        self.assertEqual(amounts["net_cash_paise"], -1000000)
        self.assertIsNone(report["seasons"][0]["cost_per_kg_rupees"])
        self.assertEqual(report["seasons"][0]["completed"], 0)
        path = f"{BASE}/seasons/{self.season}/production"
        self.client.put(path, json=dict(area_acres="2", harvest_kg="1000", completed=True)).raise_for_status()
        row = self.client.get(BASE + "/reports/actual").json()["seasons"][0]
        self.assertEqual((row["profit_per_acre_rupees"], row["cost_per_kg_rupees"], row["cost_per_quintal_rupees"],
                          row["break_even_per_kg_rupees"], row["return_percent"]),
                         ("20016.70", "20.00", "2000.00", "20.00", "200.17"))
        self.client.put(path, json=dict(area_acres="2", harvest_kg="0")).raise_for_status()
        self.assertIsNone(self.client.get(BASE + "/reports/actual").json()["seasons"][0]["break_even_per_kg_rupees"])
        second = self.create_season("Millets", "Rabi")
        empty = next(row for row in self.client.get(BASE + "/reports/actual").json()["seasons"] if row["season_id"] == second)
        self.assertIsNone(empty["return_percent"])
        self.assertEqual(empty["profit_paise"], 0)

    def test_pending_payments_identify_sales_for_the_same_buyer(self):
        groundnut = self.sale(due_on="2025-06-28")
        millet_season = self.create_season("Millets", "Rabi")
        millet = self.sale(season_id=millet_season, sale_on="2025-07-01", received_paise=0)
        rows = self.client.get(BASE + "/pending-payments").raise_for_status().json()
        self.assertEqual([(row["sale_id"], row["buyer"], row["crop"], row["season"], row["sale_on"],
                           row["paid_paise"], row["pending_paise"]) for row in rows], [
            (groundnut["id"], "Ravi", "Groundnut", "Kharif", "2025-06-10", 1000000, 5000000),
            (millet["id"], "Ravi", "Millets", "Rabi", "2025-07-01", 0, 6000000),
        ])

    def test_report_range_uses_transaction_dates_and_keeps_current_sale_balance(self):
        sale = self.sale()
        self.expense("2025-06-01", "500")
        self.expense("2025-05-01", "300")
        self.client.put(f"{BASE}/seasons/{self.season}/production", json={"area_acres": "2", "harvest_kg": "1000"}).raise_for_status()
        self.client.post(f"{BASE}/sales/{sale['id']}/payments", json={
            "request_id": uuid4().hex, "confirmed": True, "amount_paise": 2000000, "received_on": "2025-07-05",
        }).raise_for_status()
        report = self.client.get(BASE + "/reports/actual", params={"start_on": "2025-06-01", "end_on": "2025-06-30"}).raise_for_status().json()
        self.assertFalse(report["whole_season"])
        self.assertEqual([row["label"] for row in report["months"]], ["2025-06"])
        actual = report["totals"]
        self.assertEqual((actual["expenses_paise"], actual["sales_paise"], actual["profit_paise"],
                          actual["sale_cash_paise"], actual["pending_paise"]), (50000, 6000000, 5950000, 1000000, 3000000))
        self.assertTrue(actual["includes_open_season"])
        self.assertIsNone(report["seasons"][0]["profit_per_acre_rupees"])
        self.assertIsNone(report["seasons"][0]["break_even_per_quintal_rupees"])
        empty = self.client.get(BASE + "/reports/actual?end_on=2025-04-01").raise_for_status().json()
        self.assertFalse(empty["totals"]["has_profit_records"])
        self.assertEqual(empty["seasons"], [])
        invalid = self.client.get(BASE + "/reports/actual?start_on=2025-07-01&end_on=2025-06-01")
        self.assertEqual(invalid.status_code, 422)

    def test_spoken_loss_and_empty_result_are_distinct(self):
        filter_ = dict(action="financial_query", financial_query={"metric": "profit"})
        message = "ఈ పంటలో నాకు ఎంత లాభం వచ్చింది?"
        empty = self.turn(message, filter_)
        self.assertEqual(empty["financial"]["record_count"], 0)
        self.assertNotIn("రూపాయలు", empty["reply"])
        self.expense("2025-06-01", "123.45")
        loss = self.turn(message, filter_)
        self.assertEqual(loss["financial"]["total_paise"], -12345)
        self.assertTrue(loss["financial"]["provisional"])
        self.assertIn("నష్టం 123.45 రూపాయలు", loss["reply"])

    def test_zero_cost_with_recorded_sales_and_harvest(self):
        self.sale()
        self.client.put(f"{BASE}/seasons/{self.season}/production", json={
            "area_acres": "2", "harvest_kg": "1000", "completed": True,
        }).raise_for_status()
        row = self.client.get(BASE + "/reports/actual").raise_for_status().json()["seasons"][0]
        self.assertEqual(row["expenses_paise"], 0)
        self.assertEqual(row["profit_per_acre_rupees"], "30000.00")
        self.assertEqual(row["cost_per_kg_rupees"], "0.00")
        self.assertIsNone(row["return_percent"])
        self.assertFalse(row["includes_open_season"])

    def test_expense_enquiries_group_compare_and_read_filtered_entries(self):
        self.expense("2025-06-01", "120.15")
        self.expense("2025-06-30", "10", "seeds")
        millet = self.create_season("Millets", "Rabi")
        self.expense("2025-06-10", "90", "fertilizer", millet)
        self.expense("2025-05-31", "20")
        period = dict(period="custom", start_on="2025-06-01", end_on="2025-06-30")
        current = self.query("జూన్ ఖర్చులు చూపించు", **period, category="fertilizer", show_entries=True)["financial"]
        self.assertEqual(current["total_paise"], 21015)
        self.assertEqual([row["amount_paise"] for row in current["entries"]], [9000, 12015])
        top = self.query("ఎక్కువ ఖర్చు దేనికి అయింది?", **period, top_only=True)["financial"]
        self.assertEqual(top["rows"], [{"label": "ఎరువులు", "amount_paise": 21015}])
        compare = self.query("Compare crop expenses", **period, crops=["వేరుశనగ", "Millets"],
                             comparison="previous_period")["financial"]
        self.assertEqual([row["amount_paise"] for row in compare["rows"]], [13015, 9000])
        self.assertEqual(compare["previous"]["amount_paise"], 2000)
        no_crop = self.query("Unknown crop", crops=["Paddy"])["kind"]
        self.assertEqual(no_crop, "clarify")

    def test_voice_sale_confirm_and_answer_profit_using_sale_not_receipts(self):
        telugu = "నేను 10 క్వింటాళ్ల వేరుశనగను క్వింటాల్‌కు 6000 రూపాయలకు అమ్మాను."
        action = dict(action="record_sale", crop="Groundnut", sale_quantity="10", sale_quantity_evidence="10 క్వింటాళ్ల",
                      sale_unit="quintal", sale_price="6000", sale_price_evidence="6000 రూపాయలకు")
        self.assertEqual(self.turn(telugu, action)["kind"], "clarify")
        result = self.turn("కొనుగోలుదారు రవి", {**action, "sale_buyer": "రవి"}, [telugu])
        self.assertEqual(result["kind"], "proposal", result["reply"])
        self.assertEqual(result["action"]["proposal"]["amount_paise"], 6000000)
        url = BASE + "/assistant/actions/" + result["action"]["id"] + "/decision"
        self.assertEqual(self.client.get(BASE + "/sales-ledger").json(), [])
        for _ in range(2):
            self.assertEqual(self.client.post(url, json={"decision": "confirm"}).raise_for_status().json()["kind"], "confirmed")
        self.assertEqual(len(self.client.get(BASE + "/sales-ledger").json()), 1)
        self.expense("2025-06-10", "20000")
        answer = self.turn("ఈ పంటలో నాకు ఎంత లాభం వచ్చింది?", dict(action="financial_query", financial_query={"metric": "profit"}))
        self.assertEqual(answer["financial"]["total_paise"], 4000000)
        self.assertTrue(answer["financial"]["provisional"])
        self.assertTrue(answer["audio_base64"])

    def test_code_mixed_sale_transcript_keeps_quantity_and_price_roles(self):
        transcript = "నేను 10 quintal-ల వేరుశెనగను quintal-కు ₹6,000-లకు అమ్మాను."
        result = self.turn("కొనుగోలుదారు రవి", {"action": "record_sale"}, [transcript])
        sale = result["action"]["proposal"]
        self.assertEqual((sale["sale"]["quantity"], sale["sale"]["price_paise"], sale["amount_paise"]),
                         ("10", 600000, 6000000))

    def test_month_and_week_boundaries(self):
        self.assertEqual(period_bounds("last_month", date(2024, 3, 5)), (date(2024, 2, 1), date(2024, 2, 29)))
        self.assertEqual(period_bounds("last_week", date(2025, 1, 1)), (date(2024, 12, 23), date(2024, 12, 29)))
        self.assertEqual(previous_bounds(date(2024, 2, 1), date(2024, 2, 29), "last_month"),
                         (date(2024, 1, 1), date(2024, 1, 31)))
        with self.assertRaises(ValueError):
            FinancialQuery(metric="expenses", period="custom", start_on=date(2025, 2, 1), end_on=date(2025, 1, 1))

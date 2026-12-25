import os
import unittest
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app
from backend.models.profitability import ComparisonInput
from backend.services.profitability import calculate_comparison


def inputs(**overrides):
    crop = {
        "crop": "groundnut",
        "yield_per_acre": "8",
        "price_per_unit_rupees": "6000",
        "cost_per_acre_rupees": "26000",
        "additional_expenses_rupees": "5000",
        **overrides,
    }
    return {"area_acres": "2.50", "unit": "quintal", "crops": [crop]}


def estimate(**overrides):
    return calculate_comparison(ComparisonInput.model_validate(inputs(**overrides))).crops[0]


class ProfitabilityMathTests(unittest.TestCase):
    def test_standard_estimate(self):
        result = estimate()
        self.assertEqual(result.production, Decimal("20"))
        self.assertEqual(result.revenue_rupees, Decimal("120000.00"))
        self.assertEqual(result.base_cultivation_cost_rupees, Decimal("65000.00"))
        self.assertEqual(result.total_cultivation_cost_rupees, Decimal("70000.00"))
        self.assertEqual(result.profit_rupees, Decimal("50000.00"))
        self.assertEqual(result.return_percent, Decimal("71.43"))
        self.assertEqual(result.break_even_price_rupees, Decimal("3500.00"))

    def test_zero_yield(self):
        result = estimate(yield_per_acre="0")
        self.assertEqual(result.production, 0)
        self.assertEqual(result.revenue_rupees, 0)
        self.assertEqual(result.profit_rupees, Decimal("-70000"))
        self.assertEqual(result.return_percent, Decimal("-100.00"))
        self.assertIsNone(result.break_even_price_rupees)

    def test_zero_cost_and_zero_everything(self):
        for crop_yield in ("8", "0"):
            with self.subTest(crop_yield=crop_yield):
                result = estimate(
                    yield_per_acre=crop_yield, cost_per_acre_rupees="0", additional_expenses_rupees="0"
                )
                self.assertEqual(result.total_cultivation_cost_rupees, 0)
                self.assertEqual(result.profit_rupees, result.revenue_rupees)
                self.assertIsNone(result.return_percent)
                self.assertEqual(result.break_even_price_rupees, 0 if crop_yield == "8" else None)

    def test_loss_and_zero_price(self):
        loss = estimate(price_per_unit_rupees="2500")
        self.assertEqual(loss.profit_rupees, Decimal("-20000.00"))
        self.assertEqual(loss.return_percent, Decimal("-28.57"))
        self.assertEqual(loss.break_even_price_rupees, Decimal("3500.00"))
        self.assertEqual(estimate(price_per_unit_rupees="0").profit_rupees, Decimal("-70000.00"))

    def test_rounding_keeps_money_exact(self):
        request = inputs(
            yield_per_acre="3", price_per_unit_rupees="0.50",
            cost_per_acre_rupees="1.00", additional_expenses_rupees="0",
        )
        request["area_acres"] = "1.01"
        result = calculate_comparison(ComparisonInput.model_validate(request)).crops[0]
        self.assertEqual(result.production, Decimal("3.03"))
        self.assertEqual(result.revenue_rupees, Decimal("1.52"))
        self.assertEqual(result.total_cultivation_cost_rupees, Decimal("1.01"))
        self.assertEqual(result.profit_rupees, Decimal("0.51"))
        self.assertEqual(result.break_even_price_rupees, Decimal("0.34"))


class ProfitabilityAPITests(unittest.TestCase):
    endpoint = "/api/profitability/compare"

    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"RAITHUVOICE_DB_PATH": str(Path(folder) / "test.sqlite3")}))
        self.client = self.enterContext(TestClient(app))

    def test_three_crops_and_deterministic_result(self):
        payload = inputs()
        payload["crops"].append(inputs(crop="red_gram", yield_per_acre="0")["crops"][0])
        payload["crops"].append(inputs(crop="millets", cost_per_acre_rupees="0", additional_expenses_rupees="0")["crops"][0])
        first = self.client.post(self.endpoint, json=payload)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(self.client.post(self.endpoint, json=payload).json(), first.json())
        result = first.json()
        self.assertEqual([row["crop"] for row in result["crops"]], ["groundnut", "red_gram", "millets"])
        self.assertEqual(result["crops"][0]["profit_rupees"], "50000.00")
        self.assertIsNone(result["crops"][1]["break_even_price_rupees"])
        self.assertIsNone(result["crops"][2]["return_percent"])
        self.assertEqual(result["highest_profit_rupees"], "120000.00")

    def test_negative_and_invalid_inputs(self):
        payloads = [{**inputs(), "area_acres": area} for area in ("0", "-3", "0.001", "100000.01")]
        payloads.extend(inputs(**{field: "-0.01"}) for field in (
            "yield_per_acre", "price_per_unit_rupees", "cost_per_acre_rupees", "additional_expenses_rupees",
        ))
        payloads.extend([
            inputs(crop="other"), inputs(yield_per_acre="100000.001"), inputs(price_per_unit_rupees="1e2"),
            inputs(additional_expenses_rupees="1.234"), inputs(cost_per_acre_rupees=1.0),
            {**inputs(), "crops": []}, {**inputs(), "crops": inputs()["crops"] * 2},
        ])
        for payload in payloads:
            with self.subTest(payload=payload):
                self.assertEqual(self.client.post(self.endpoint, json=payload).status_code, 422)


if __name__ == "__main__":
    unittest.main()

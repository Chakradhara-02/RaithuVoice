import os
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app

BASE = "/api/farm"
PROFILE = {
    "name": "Test farmer", "district": "Test district", "area_acres": "3.25",
    "soil_type": "Test soil", "irrigation_type": "Test irrigation",
    "crops": ["Paddy", "Maize"],
}


class FarmDatabaseTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.db_path = Path(directory) / "test.sqlite3"
        self.enterContext(patch.dict(os.environ, {"RAITHUVOICE_DB_PATH": str(self.db_path)}))

    def session(self, client):
        response = client.post(f"{BASE}/session")
        self.assertEqual(response.status_code, 204)
        return client.cookies.get("rv_farm_session")

    def add_season(self, client, name, crop):
        response = client.post(f"{BASE}/seasons", json={"name": name, "crop": crop})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["id"]

    @staticmethod
    def expense(season_id, amount="0.10", category="seeds"):
        return {
            "season_id": season_id, "description": "Test purchase", "category": category,
            "amount_rupees": amount, "spent_on": "2026-12-24",
        }

    def test_crud_grouping_and_restart(self):
        with TestClient(app) as client:
            self.assertEqual(client.get(f"{BASE}/workspace").status_code, 401)
            token = self.session(client)
            self.assertIsNone(client.get(f"{BASE}/profile").json())
            self.assertEqual(client.put(f"{BASE}/profile", json=PROFILE).status_code, 200)
            updated = {**PROFILE, "area_acres": "4.75"}
            self.assertEqual(client.put(f"{BASE}/profile", json=updated).json()["area_acres"], "4.75")
            paddy = self.add_season(client, "Test monsoon", "Paddy")
            maize = self.add_season(client, "Test winter", "Maize")
            self.assertEqual(client.get(f"{BASE}/seasons/{paddy}").json()["crop"], "Paddy")
            self.assertEqual(client.put(f"{BASE}/seasons/{paddy}", json={"name": "Updated", "crop": "Paddy"}).status_code, 200)
            self.assertEqual(len(client.get(f"{BASE}/seasons").json()), 2)
            first = client.post(f"{BASE}/expenses", json=self.expense(paddy))
            second = client.post(f"{BASE}/expenses", json=self.expense(paddy, "0.20"))
            third = client.post(f"{BASE}/expenses", json=self.expense(maize, "12.35", "labour"))
            self.assertEqual([first.status_code, second.status_code, third.status_code], [201] * 3)
            first_id = first.json()["id"]
            self.assertEqual(client.get(f"{BASE}/expenses/{first_id}").json()["amount_paise"], 10)
            self.assertEqual(client.put(f"{BASE}/expenses/{first_id}", json=self.expense(paddy, "0.30")).json()["amount_paise"], 30)
            self.assertEqual(client.delete(f"{BASE}/seasons/{paddy}").status_code, 409)
            summary = client.get(f"{BASE}/expenses/summary").json()
            self.assertEqual(summary["total_paise"], 1285)
            self.assertEqual({row["label"]: row["amount_paise"] for row in summary["by_crop"]}, {"Paddy": 50, "Maize": 1235})
            self.assertEqual({row["label"]: row["amount_paise"] for row in summary["by_category"]}, {"seeds": 50, "labour": 1235})
            self.assertEqual({row["season_id"]: row["amount_paise"] for row in summary["by_season"]}, {paddy: 50, maize: 1235})
            self.assertEqual(len(client.get(f"{BASE}/expenses", params={"crop":"paddy","season_id":paddy,"category":"seeds"}).json()), 2)
            self.assertEqual(client.get(f"{BASE}/expenses/summary", params={"category":"seeds"}).json()["total_paise"], 50)
        with closing(sqlite3.connect(self.db_path)) as db:
            self.assertEqual(db.execute("SELECT amount_paise, typeof(amount_paise) FROM expenses WHERE id = ?", (first_id,)).fetchone(), (30, "integer"))
        with TestClient(app) as restarted:
            restarted.cookies.set("rv_farm_session", token, path="/api/farm")
            self.assertEqual(restarted.get(f"{BASE}/workspace").json()["summary"]["total_paise"], 1285)
            self.assertEqual(restarted.get(f"{BASE}/profile").json()["area_acres"], "4.75")
            self.assertEqual(restarted.delete(f"{BASE}/expenses/{first_id}").status_code, 204)
            self.assertEqual(restarted.get(f"{BASE}/expenses/{first_id}").status_code, 404)
            self.assertEqual(restarted.delete(f"{BASE}/expenses/{second.json()['id']}").status_code, 204)
            self.assertEqual(restarted.delete(f"{BASE}/seasons/{paddy}").status_code, 204)
            self.assertEqual(restarted.get(f"{BASE}/seasons/{paddy}").status_code, 404)
            self.assertEqual(restarted.delete(f"{BASE}/profile").status_code, 204)
            blank = restarted.get(f"{BASE}/workspace").json()
            self.assertIsNone(blank["profile"])
            self.assertEqual(blank["expenses"], [])
            self.assertEqual(blank["seasons"], [])

    def test_validation_and_isolation(self):
        with TestClient(app) as owner, TestClient(app) as other:
            token = self.session(owner)
            again = owner.post(f"{BASE}/session")
            self.assertEqual(again.status_code, 204)
            self.assertNotIn("set-cookie", again.headers)
            self.assertNotEqual(self.session(other), token)
            self.assertEqual(owner.put(f"{BASE}/profile", json={**PROFILE, "area_acres": "0"}).status_code, 422)
            self.assertEqual(owner.put(f"{BASE}/profile", json={**PROFILE, "crops": ["Paddy", "paddy"]}).status_code, 422)
            self.assertEqual(owner.put(f"{BASE}/profile", json=PROFILE).status_code, 200)
            self.assertEqual(other.put(f"{BASE}/profile", json={**PROFILE, "name": "Separate test farmer"}).status_code, 200)
            season = self.add_season(owner, "Test season", "Paddy")
            self.assertEqual(owner.post(f"{BASE}/seasons", json={"name": "test season", "crop": "paddy"}).status_code, 409)
            for amount in ["0", "-1", "1.001", "1e2", "100000000.01", 5.5]:
                with self.subTest(amount=amount):
                    self.assertEqual(owner.post(f"{BASE}/expenses", json=self.expense(season, amount)).status_code, 422)
            self.assertEqual(owner.post(f"{BASE}/expenses", json=self.expense(season, category="unknown")).status_code, 422)
            self.assertEqual(owner.post(f"{BASE}/expenses", json={**self.expense(season), "spent_on": "2026-02-30"}).status_code, 422)
            record = owner.post(f"{BASE}/expenses", json=self.expense(season)).json()
            self.assertEqual(other.get(f"{BASE}/expenses").json(), [])
            self.assertEqual(other.get(f"{BASE}/expenses/summary").json()["total_paise"], 0)
            for method in ["GET", "PUT", "DELETE"]:
                with self.subTest(method=method):
                    payload = {"json": self.expense(season)} if method == "PUT" else {}
                    self.assertEqual(other.request(method, f"{BASE}/expenses/{record['id']}", **payload).status_code, 404)
                    payload = {"json": {"name": "Unauthorized", "crop": "Paddy"}} if method == "PUT" else {}
                    self.assertEqual(other.request(method, f"{BASE}/seasons/{season}", **payload).status_code, 404)
            self.assertEqual(other.post(f"{BASE}/expenses", json=self.expense(season)).status_code, 404)
            self.assertEqual(other.delete(f"{BASE}/profile").status_code, 204)
            self.assertEqual(owner.get(f"{BASE}/expenses/{record['id']}").status_code, 200)


if __name__ == "__main__":
    unittest.main()

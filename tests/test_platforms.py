import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app

V1 = "/api/v1"


class PlatformTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"RAITHUVOICE_DB_PATH": str(Path(folder) / "platform.sqlite3")}))
        self.web = self.enterContext(TestClient(app))
        self.mobile = self.enterContext(TestClient(app))

    def test_mobile_uses_same_workspace_and_can_revoke_session(self):
        self.web.post("/api/farm/session").raise_for_status()
        profile = dict(name="Test farmer", district="Test district", area_acres="3",
                       soil_type="Loam", irrigation_type="Rainfed", crops=["Groundnut"])
        self.web.put(V1 + "/farm/profile", json=profile).raise_for_status()
        season = self.web.post(V1 + "/farm/seasons", json={"crop": "Groundnut", "name": "Test season"}).json()["id"]
        issue = self.web.post(V1 + "/auth/mobile/pairings")
        self.assertEqual(issue.status_code, 201, issue.text)
        self.assertEqual(issue.headers["cache-control"], "no-store")
        payload = {"code": issue.json()["code"]}
        exchange = self.mobile.post(V1 + "/auth/mobile/sessions", json=payload)
        self.assertEqual(exchange.status_code, 201, exchange.text)
        self.assertEqual(self.web.post(V1 + "/auth/mobile/sessions", json=payload).status_code, 401)
        headers = {"Authorization": "Bearer " + exchange.json()["access_token"]}
        self.assertEqual(self.mobile.get(V1 + "/farm/profile", headers=headers).json()["name"], "Test farmer")
        expense = self.mobile.post(V1 + "/farm/expenses", headers=headers, json={
            "description": "Test purchase", "amount_rupees": "12.50", "category": "seeds",
            "season_id": season, "spent_on": "2026-12-25",
        })
        self.assertEqual(expense.status_code, 201, expense.text)
        self.assertEqual(self.web.get(V1 + "/farm/workspace").json()["summary"]["total_paise"], 1250)
        self.assertEqual(self.mobile.post(V1 + "/auth/mobile/pairings", headers=headers).status_code, 401)
        self.assertEqual(self.mobile.delete(V1 + "/auth/mobile/sessions/current", headers=headers).status_code, 204)
        failure = self.mobile.get(V1 + "/farm/workspace", headers=headers)
        self.assertEqual(failure.status_code, 401)
        self.assertEqual(failure.json()["error"]["request_id"], failure.headers["X-Request-ID"])
        self.assertEqual(self.web.get(V1 + "/farm/workspace").status_code, 200)

    def test_expired_code_and_invalid_requests(self):
        self.web.post("/api/farm/session").raise_for_status()
        with patch("backend.routes.devices.time.time", return_value=100):
            code = self.web.post(V1 + "/auth/mobile/pairings").json()["code"]
        with patch("backend.routes.devices.time.time", return_value=400):
            self.assertEqual(self.mobile.post(V1 + "/auth/mobile/sessions", json={"code": code}).status_code, 401)
        invalid = self.mobile.post(V1 + "/auth/mobile/sessions", json={"code": "invalid-secret"})
        self.assertEqual(invalid.status_code, 422)
        self.assertNotIn("invalid-secret", invalid.text)
        self.assertEqual(self.web.post(V1 + "/auth/mobile/pairings", headers={"Sec-Fetch-Site": "cross-site"}).status_code, 403)
        self.assertEqual(self.mobile.get(V1 + "/farm/workspace").status_code, 401)
        self.mobile.post(V1 + "/farm/session").raise_for_status()
        self.assertIsNone(self.mobile.get(V1 + "/farm/workspace").json()["profile"])

    def test_legacy_browser_cookie_is_promoted_without_new_workspace(self):
        self.web.post("/api/farm/session").raise_for_status()
        cookie = self.web.cookies.get("rv_farm_session")
        self.web.cookies.clear()
        self.web.cookies.set("rv_farm_session", cookie, path="/api/farm")
        self.assertEqual(self.web.get(V1 + "/farm/workspace").status_code, 401)
        self.web.post("/api/farm/session").raise_for_status()
        self.assertEqual(self.web.cookies.get("rv_farm_api_session"), cookie)
        self.assertEqual(self.web.get(V1 + "/farm/workspace").status_code, 200)

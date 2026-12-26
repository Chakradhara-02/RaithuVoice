import os
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

from backend import database
from backend.main import app

FARM = "/api/v1/farm"
MOBILE = "/api/v1/auth/mobile"
CODE = "test-only-enrollment-credential"
PROFILE = dict(name="Fixture", district="Anantapur", area_acres="2", soil_type="Loam",
               irrigation_type="Rainfed", crops=["Groundnut"])


class AccessAuditTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.db = Path(directory) / "audit.sqlite3"
        self.enterContext(patch.dict(os.environ, {
            "RAITHUVOICE_DB_PATH": str(self.db), "RAITHUVOICE_LOCAL_AI": "0",
            "RAITHUVOICE_AI_ACCESS_CODE": CODE, "RAITHUVOICE_AI_UNITS_PER_MINUTE": "60",
            "RAITHUVOICE_AI_UNITS_PER_DAY": "360", "RAITHUVOICE_AI_GLOBAL_UNITS_PER_DAY": "3600",
            "RAITHUVOICE_REQUESTS_PER_MINUTE": "180", "RAITHUVOICE_ANONYMOUS_PER_MINUTE": "60",
        }))
        self.enterContext(patch("backend.services.api_access.time.time", return_value=1_800_000_005))
        self.web = self.enterContext(TestClient(app))

    def initialize(self, client, *, enroll=False):
        client.post("/api/farm/session").raise_for_status()
        if enroll:
            client.post(FARM + "/ai-access", json={"code": CODE}).raise_for_status()

    def chat(self, client, prefix="/api", **kwargs):
        return client.post(prefix + "/chat", json={"message": "Question"}, **kwargs)

    def test_no_public_credit_spend_and_rotation_blocks_old_grants(self):
        with patch("backend.routes.api.generate_reply", return_value="Reply") as generate:
            for prefix in ("/api", "/api/v1"):
                for endpoint in ("/chat", "/speak", "/transcribe", "/voice-chat", "/farm/assistant/turn",
                                 "/farm/assistant/voice", "/farm/receipt-scans", "/farm/crop-assessment"):
                    self.assertEqual(self.web.post(prefix + endpoint).status_code, 401)
                self.assertEqual(self.web.get(prefix + "/farm/receipt-scans/" + "a" * 32).status_code, 401)
                self.assertEqual(self.web.post(prefix + "/farm/seasons/3/budget/summary").status_code, 401)
            self.initialize(self.web)
            self.assertFalse(self.web.get(FARM + "/ai-access").json()["enabled"])
            self.assertEqual(self.chat(self.web).status_code, 403)
            self.assertEqual(self.web.post(FARM + "/ai-access", json={"code": "incorrect-test-enrollment-code"}).status_code, 403)
            generate.assert_not_called()
            self.initialize(self.web, enroll=True)
            self.assertEqual(self.chat(self.web).json()["reply"], "Reply")
            with patch.dict(os.environ, {"RAITHUVOICE_AI_ACCESS_CODE": "new-test-only-enrollment-credential"}):
                self.assertEqual(self.chat(self.web).status_code, 403)
            generate.assert_called_once()

    def test_web_and_mobile_share_the_farm_quota_and_aliases(self):
        self.initialize(self.web, enroll=True)
        pairing = self.web.post(MOBILE + "/pairings").raise_for_status().json()
        with TestClient(app) as phone, patch.dict(os.environ, {"RAITHUVOICE_AI_UNITS_PER_MINUTE": "2"}), patch(
            "backend.routes.api.generate_reply", return_value="Reply",
        ) as generate:
            response = phone.post(MOBILE + "/sessions", json={"code": pairing["code"]})
            phone.headers["Authorization"] = "Bearer " + response.raise_for_status().json()["access_token"]
            self.assertEqual(self.chat(self.web).status_code, 200)
            self.assertEqual(self.chat(phone, "/api/v1").status_code, 200)
            limited = self.chat(self.web, "/api/v1")
            self.assertEqual(limited.status_code, 429)
            self.assertEqual(limited.headers["Retry-After"], "55")
            self.assertIn("no-store", limited.headers["Cache-Control"])
            self.assertEqual(generate.call_count, 2)
            with patch("backend.services.api_access.time.time", return_value=1_800_000_061):
                self.assertEqual(self.chat(phone).status_code, 200)

    def test_global_budget_and_independent_non_ai_limits(self):
        with TestClient(app) as other, patch.dict(os.environ, {"RAITHUVOICE_AI_GLOBAL_UNITS_PER_DAY": "1"}), patch(
            "backend.routes.api.generate_reply", return_value="Reply",
        ) as generate:
            self.initialize(self.web, enroll=True)
            self.initialize(other, enroll=True)
            self.assertEqual(self.chat(self.web).status_code, 200)
            self.assertEqual(self.chat(other).status_code, 429)
            generate.assert_called_once()
            self.assertEqual(other.get(FARM + "/workspace").status_code, 200)
            with patch.dict(os.environ, {"RAITHUVOICE_REQUESTS_PER_MINUTE": "1"}):
                self.assertEqual(other.get(FARM + "/workspace").status_code, 429)
                self.assertEqual(other.get("/api/v1/health").status_code, 200)

    def test_enrollment_ip_quota_and_loopback_guard(self):
        with patch.dict(os.environ, {"RAITHUVOICE_ANONYMOUS_PER_MINUTE": "2"}):
            self.initialize(self.web)
            invalid = self.web.post(FARM + "/ai-access", json={"code": "incorrect-test-enrollment-code"})
            self.assertEqual(invalid.status_code, 403)
            self.assertEqual(self.web.post(FARM + "/ai-access", json={"code": CODE}).status_code, 429)
        with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50001)) as local, patch.dict(
            os.environ, {"RAITHUVOICE_LOCAL_AI": "1"},
        ), patch("backend.routes.api.generate_reply", return_value="Reply") as generate:
            self.initialize(local)
            blocked = self.chat(local, headers={"X-Forwarded-Host": "public.example"})
            self.assertEqual(blocked.status_code, 403)
            generate.assert_not_called()
            self.assertEqual(self.chat(local).status_code, 200)

    def test_timeout_and_connection_errors_are_safe(self):
        self.initialize(self.web, enroll=True)
        for kind, status in ((httpx.ReadTimeout, 504), (httpx.ConnectError, 502)):
            with self.subTest(kind=kind), patch("backend.routes.api.generate_reply", side_effect=kind("internal")):
                response = self.chat(self.web, "/api/v1")
                self.assertEqual(response.status_code, status)
                self.assertNotIn("internal", response.text)

    def test_v5_migration_preserves_records_and_is_restart_safe(self):
        self.initialize(self.web)
        self.web.put(FARM + "/profile", json=PROFILE).raise_for_status()
        with closing(sqlite3.connect(self.db)) as db:
            db.executescript("DROP TABLE ai_access_grants; DROP TABLE api_quota; PRAGMA user_version=5;")
        database.initialize_database()
        database.initialize_database()
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 6)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual(self.web.get(FARM + "/profile").json(), PROFILE)

    def test_parallel_manual_expense_retries_and_export_authorization(self):
        self.initialize(self.web)
        self.web.put(FARM + "/profile", json=PROFILE).raise_for_status()
        season = self.web.post(FARM + "/seasons", json={"name": "Kharif", "crop": "Groundnut"}).json()["id"]
        payload = dict(season_id=season, description="Seed", category="seeds", amount_rupees="12.34", spent_on="2026-06-01")
        headers = {"Idempotency-Key": str(uuid4())}
        with ThreadPoolExecutor(2) as pool:
            receipts = list(pool.map(lambda _: self.web.post(FARM + "/expenses", json=payload, headers=headers), range(2)))
        self.assertEqual([r.status_code for r in receipts], [201, 201])
        self.assertEqual(receipts[0].json(), receipts[1].json())
        self.assertEqual(self.web.post(FARM + "/expenses", json={**payload, "amount_rupees": "12.35"}, headers=headers).status_code, 409)
        self.assertEqual([e["amount_paise"] for e in self.web.get(FARM + "/expenses").json()], [1234])
        with TestClient(app) as outsider:
            self.assertEqual(outsider.get(FARM + "/expenses").status_code, 401)
            self.assertEqual(outsider.get(FARM + "/reports/financial").status_code, 401)
            original_report = self.web.get(FARM + "/reports/financial")
            self.assertEqual(original_report.json()["totals"]["expenses_paise"], 1234)
            self.assertIn("no-store", original_report.headers["Cache-Control"])
            self.initialize(outsider)
            self.assertEqual(outsider.get(FARM + "/expenses").json(), [])
            self.assertEqual(outsider.get(FARM + "/reports/financial").json()["seasons"], [])

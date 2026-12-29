"""
test_auth.py - sign-in, sessions and the lock on /api/ routes (auth_api.py).

Every route of the real server is checked, so a new endpoint can't be added without the lock.
Run with:
    python "city flow model/scripts/test_auth.py"
"""

import json
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER_DIR = os.path.dirname(HERE)
sys.path.insert(0, SERVER_DIR)
sys.path.append(os.path.join(os.path.dirname(SERVER_DIR), "prototype"))

_TMP = tempfile.mkdtemp(prefix="verociti_auth_")
os.environ["VEROCITI_SECRETS_FILE"] = os.path.join(_TMP, "auth_secrets.json")
os.environ["VEROCITI_API_KEY"] = "test-api-key"
os.environ["VEROCITI_CORS_ORIGINS"] = "https://dash.example.com"
os.environ.pop("TEAM_MEMBERS", None)
# Leave this laptop's real board alone: no saved phone address, no Arduino.
os.environ["LED_BOARD_CONFIG"] = os.path.join(_TMP, "board.json")
with open(os.environ["LED_BOARD_CONFIG"], "w", encoding="utf-8") as f:
    f.write('{"port": "off"}')

import database  # noqa: E402
database.DB_PATH = os.path.join(_TMP, "traffic.db")
sys.modules["tracking_api"] = types.SimpleNamespace(register_tracking_routes=lambda app: None)

import auth_api  # noqa: E402
import server_standalone as srv  # noqa: E402

DEMO = {"email": auth_api.DEMO_ACCOUNT["email"], "password": auth_api.DEMO_ACCOUNT["password"]}


class TestAuth(unittest.TestCase):
    def setUp(self):
        auth_api._failures.clear()
        self.client = srv.app.test_client()

    def test_every_api_route_is_locked(self):
        checked = 0
        for rule in srv.app.url_map.iter_rules():
            if not rule.rule.startswith("/api/") or rule.rule.startswith("/api/auth/"):
                continue
            path = rule.rule
            for arg in rule.arguments:
                path = path.replace(f"<int:{arg}>", "1").replace(f"<path:{arg}>", "x").replace(f"<{arg}>", "x")
            for method in rule.methods - {"HEAD", "OPTIONS"}:
                self.assertEqual(self.client.open(path, method=method).status_code, 401, f"{method} {path}")
                checked += 1
        self.assertGreater(checked, 15)

    def test_odd_paths_do_not_slip_past(self):
        for path in ("//api/state", "/api//state", "/%61pi/state", "/api/auth/../state"):
            r = self.client.get(path, follow_redirects=True)
            self.assertNotIn(b'"agents"', r.data, path)

    def test_sign_in_opens_the_api_and_sign_out_closes_it(self):
        r = self.client.post("/api/auth/login", json=DEMO)
        self.assertTrue(r.get_json()["success"])
        cookie = r.headers["Set-Cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Lax", cookie)
        self.assertEqual(self.client.get("/api/state").status_code, 200)
        self.assertEqual(self.client.get("/api/auth/session").get_json()["user"]["email"], DEMO["email"])
        self.client.post("/api/auth/logout")
        self.assertEqual(self.client.get("/api/state").status_code, 401)
        self.assertIsNone(self.client.get("/api/auth/session").get_json()["user"])

    def test_wrong_password_and_lockout(self):
        for _ in range(auth_api.MAX_FAILURES):
            r = self.client.post("/api/auth/login", json={**DEMO, "password": "nope"})
            self.assertEqual(r.status_code, 401)
        self.assertEqual(self.client.post("/api/auth/login", json=DEMO).status_code, 429)
        self.assertEqual(self.client.get("/api/state").status_code, 401)

    def test_non_text_credentials_are_refused_cleanly(self):
        self.assertEqual(self.client.post("/api/auth/login", json={"email": 5, "password": [1]}).status_code, 401)

    def test_forged_cookie_is_refused(self):
        self.client.set_cookie("verociti_session", "eyJlbWFpbCI6ImRlbW9AdmVyb2NpdGkuZGV2In0.fake.signature")
        self.assertEqual(self.client.get("/api/state").status_code, 401)

    def test_api_key(self):
        self.assertEqual(self.client.get("/api/state", headers={"X-API-Key": "test-api-key"}).status_code, 200)
        self.assertEqual(self.client.get("/api/state", headers={"X-API-Key": "wrong"}).status_code, 401)

    def test_team_accounts_replace_the_demo_account(self):
        team = json.dumps([{"email": "a@example.com", "password": "secret-a"}])
        with mock.patch.dict(os.environ, {"TEAM_MEMBERS": team}):
            self.assertEqual(self.client.post("/api/auth/login", json=DEMO).status_code, 401)
            self.assertNotIn("demo", self.client.get("/api/auth/session").get_json())
            ok = self.client.post("/api/auth/login", json={"email": "a@example.com", "password": "secret-a"})
            self.assertEqual(ok.status_code, 200)
            self.assertEqual(self.client.get("/api/state").status_code, 200)
        # Removed from the team: the session they still hold stops working.
        self.assertEqual(self.client.get("/api/state").status_code, 401)

    def test_cors_only_for_listed_origins(self):
        other = self.client.get("/api/auth/session", headers={"Origin": "https://evil.example"})
        self.assertNotIn("Access-Control-Allow-Origin", other.headers)
        listed = self.client.get("/api/auth/session", headers={"Origin": "https://dash.example.com"})
        self.assertEqual(listed.headers["Access-Control-Allow-Origin"], "https://dash.example.com")

    def test_generated_secrets_are_kept(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("VEROCITI_API_KEY")
            first = auth_api.load_secrets()
            self.assertGreater(len(first["api_key"]), 30)
            self.assertEqual(first, auth_api.load_secrets())


if __name__ == "__main__":
    unittest.main()

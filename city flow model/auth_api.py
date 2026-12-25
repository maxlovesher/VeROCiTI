"""
auth_api.py - Server-side team sign-in, and the lock on every /api/ route.

Accounts come from the TEAM_MEMBERS environment variable (a JSON list), so no credentials are stored in the
source code or shipped to the browser. Each account gives "password_sha256" (recommended) or "password".
Without TEAM_MEMBERS a single public demo account is enabled so a fresh deployment still works.

Signing in sets a signed, HttpOnly session cookie. Every /api/ route except /api/auth/* needs that cookie, or an
X-API-Key header for scripts. There is deliberately no "requests from this computer are trusted" rule: the Vite
dev server forwards every phone and laptop on the network as 127.0.0.1.

The cookie-signing key and the API key come from VEROCITI_SECRET_KEY and VEROCITI_API_KEY. When unset they are
generated once and kept in data/auth_secrets.json (git-ignored), so sessions survive a restart.
"""

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from datetime import timedelta

from flask import jsonify, request, session

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SECRETS_PATH = os.environ.get("VEROCITI_SECRETS_FILE", os.path.join(BASE_DIR, "data", "auth_secrets.json"))
SESSION_HOURS = 12

DEMO_ACCOUNT = {
    "email": "demo@verociti.dev",
    "password": "verociti-demo",
    "name": "Demo Operator",
    "role": "System Operator",
    "badge": "",
    "department": "Traffic Operations",
}

MAX_FAILURES = 8        # failed attempts per client within WINDOW_SECONDS lock that client out
WINDOW_SECONDS = 300
_failures = {}
_lock = threading.Lock()


def _load_accounts():
    raw = os.environ.get("TEAM_MEMBERS", "").strip()
    if not raw:
        return [DEMO_ACCOUNT]
    try:
        accounts = [a for a in json.loads(raw) if isinstance(a, dict) and a.get("email")]
    except (ValueError, TypeError):
        print("[Auth] TEAM_MEMBERS is not valid JSON; falling back to the demo account.")
        return [DEMO_ACCOUNT]
    return accounts or [DEMO_ACCOUNT]


def _normalize_email(email):
    e = str(email or "").strip().lower()
    if e.endswith("@kiit.acin"):  # common typo: missing dot
        e = e.replace("@kiit.acin", "@kiit.ac.in")
    elif "@" not in e and len(e) >= 6:  # roll number only
        e = f"{e}@kiit.ac.in"
    return e


def _password_ok(account, supplied):
    supplied = str(supplied or "").strip()
    if account.get("password_sha256"):
        digest = hashlib.sha256(supplied.encode("utf-8")).hexdigest()
        return hmac.compare_digest(digest, str(account["password_sha256"]).strip().lower())
    stored = str(account.get("password", ""))
    return bool(stored) and hmac.compare_digest(supplied.encode("utf-8"), stored.encode("utf-8"))


def _client_key():
    # Behind a proxy the last X-Forwarded-For entry is the one the proxy itself appended.
    forwarded = request.headers.get("X-Forwarded-For", "")
    return (forwarded.split(",")[-1].strip() if forwarded else request.remote_addr) or "unknown"


def _locked_out(key, now):
    with _lock:
        recent = [t for t in _failures.get(key, []) if now - t < WINDOW_SECONDS]
        _failures[key] = recent
        return len(recent) >= MAX_FAILURES


def load_secrets():
    """{"session_key", "api_key"}: from the environment, else generated once and kept on this computer."""
    found = {}
    try:
        with open(SECRETS_PATH, encoding="utf-8") as f:
            stored = json.load(f)
        if isinstance(stored, dict):
            found = {k: v for k, v in stored.items() if isinstance(v, str) and v}
    except (OSError, ValueError):
        pass
    missing = [k for k in ("session_key", "api_key") if k not in found]
    if missing:
        found.update({k: secrets.token_urlsafe(32) for k in missing})
        try:
            os.makedirs(os.path.dirname(SECRETS_PATH), exist_ok=True)
            with open(SECRETS_PATH, "w", encoding="utf-8") as f:
                json.dump(found, f, indent=2)
        except OSError as err:
            print(f"[Auth] Could not save {SECRETS_PATH} ({err}); everyone signs in again after a restart.")
    return {
        "session_key": os.environ.get("VEROCITI_SECRET_KEY") or found["session_key"],
        "api_key": os.environ.get("VEROCITI_API_KEY") or found["api_key"],
    }


def _public_profile(account):
    return {
        "email": account["email"],
        "name": account.get("name", ""),
        "role": account.get("role", "System Operator"),
        "badge": account.get("badge", ""),
        "department": account.get("department", "Traffic Operations"),
    }


def current_account():
    """The signed-in account, or None. Looked up each time, so removing a member ends their session."""
    email = session.get("email")
    if not email:
        return None
    return next((a for a in _load_accounts() if a["email"] == email), None)


def _is_protected():
    rule = request.url_rule.rule if request.url_rule else ""
    return any(p.startswith("/api/") and not p.startswith("/api/auth/") for p in (rule, request.path))


def register_auth_routes(app):
    keys = load_secrets()
    app.secret_key = keys["session_key"]
    app.config.update(
        SESSION_COOKIE_NAME="verociti_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",      # other websites can't send commands with the operator's cookie
        SESSION_COOKIE_SECURE=bool(os.environ.get("RENDER")),  # HTTPS there; plain HTTP on a laptop
        PERMANENT_SESSION_LIFETIME=timedelta(hours=SESSION_HOURS),
    )
    allowed_origins = {o.strip().rstrip("/") for o in os.environ.get("VEROCITI_CORS_ORIGINS", "").split(",") if o.strip()}

    @app.before_request
    def require_sign_in():
        if request.method == "OPTIONS" or not _is_protected():
            return None
        supplied = request.headers.get("X-API-Key", "")
        if supplied and hmac.compare_digest(supplied.encode("utf-8"), keys["api_key"].encode("utf-8")):
            return None
        if current_account():
            return None
        return jsonify({"ok": False, "success": False, "error": "Please sign in first."}), 401

    @app.after_request
    def add_cors_headers(response):
        # The dashboard is served from the same origin, so other origins get nothing unless listed.
        origin = request.headers.get("Origin", "")
        if origin in allowed_origins:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Credentials"] = "true"
            response.headers["Access-Control-Allow-Headers"] = "Content-Type, X-API-Key"
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, DELETE, OPTIONS"
            response.headers.add("Vary", "Origin")
        return response

    @app.route("/api/auth/login", methods=["POST"])
    def team_login():
        data = request.get_json(silent=True) or {}
        email, password = data.get("email"), data.get("password")
        if not (str(email or "").strip() and str(password or "").strip()):
            return jsonify({"success": False,
                            "error": "Please provide both authorized email and security passcode."}), 400

        key, now = _client_key(), time.time()
        if _locked_out(key, now):
            return jsonify({"success": False, "error": "Too many failed attempts. Try again in a few minutes."}), 429

        wanted = _normalize_email(email)
        for account in _load_accounts():
            member = str(account["email"]).strip().lower()
            if wanted in (member, member.replace(".ac.in", ".acin")) and _password_ok(account, password):
                session.clear()
                session["email"] = account["email"]
                session.permanent = True
                return jsonify({"success": True, "user": {**_public_profile(account), "loginTime": int(now * 1000)}})

        with _lock:
            _failures.setdefault(key, []).append(now)
        return jsonify({"success": False,
                        "error": "Access Denied: Unrecognized email or incorrect security passcode."}), 401

    @app.route("/api/auth/session")
    def team_session():
        account = current_account()
        body = {"user": _public_profile(account) if account else None}
        if _load_accounts() == [DEMO_ACCOUNT]:
            # No team accounts set up: the sign-in screen offers the public demo account.
            body["demo"] = {"email": DEMO_ACCOUNT["email"], "password": DEMO_ACCOUNT["password"]}
        return jsonify(body)

    @app.route("/api/auth/logout", methods=["POST"])
    def team_logout():
        session.clear()
        return jsonify({"success": True})

"""
Account Recovery & Verification verification suite.

Plain-stdlib runner (no pytest), matching tests/test_isolation.py:

    py -m tests.test_recovery        (from backend/)

Runs against a throwaway temp DB. EMAIL_MODE=console + EXPOSE_DEV_LINKS=1 so the
raw verification/reset links come back in the API responses and can be exercised
end-to-end without an email server.
"""
from __future__ import annotations

import os
import sys
import tempfile

# ---- isolate config + DB before importing the app -------------------------
_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["CAP_DB_PATH"] = _tmp.name
os.environ["CAP_ENV"] = "development"
os.environ["CAP_ALLOWED_ORIGINS"] = "http://localhost:3020"
os.environ["CAP_ALLOW_DEMO_UPGRADE"] = "1"
os.environ["CAP_EMAIL_MODE"] = "console"
os.environ["CAP_EXPOSE_DEV_LINKS"] = "1"

from urllib.parse import urlparse, parse_qs          # noqa: E402
from fastapi.testclient import TestClient            # noqa: E402

from app import auth as authlib                       # noqa: E402
import app.ratelimit as ratelimit                     # noqa: E402
import main                                           # noqa: E402

_passed = 0
_failed = 0


def check(name, cond, detail=""):
    global _passed, _failed
    if cond:
        _passed += 1
        print(f"  PASS  {name}")
    else:
        _failed += 1
        print(f"  FAIL  {name}  {detail}")


def _client() -> TestClient:
    main.init_db()
    ratelimit.reset()
    return TestClient(main.app)


def _tok(link: str) -> str:
    return parse_qs(urlparse(link).query).get("verify", parse_qs(urlparse(link).query).get("reset"))[0]


def _register(c, email, pw="secret123"):
    return c.post("/api/auth/register", json={"email": email, "password": pw, "name": "U"})


# ---------------------------------------------------------------------------
def test_register_issues_unverified_and_verifies():
    print("registration -> unverified -> verify flow")
    c = _client()
    r = _register(c, "v1@test.com").json()
    check("new user starts unverified", r["user"]["email_verified"] is False, str(r["user"]))
    check("verification_sent flag true", r.get("verification_sent") is True)
    link = r.get("dev_verify_link")
    check("dev verify link present (?verify=)", bool(link) and "verify=" in link, str(link))

    # Verify with the token.
    vr = c.post("/api/auth/verify-email", json={"token": _tok(link)})
    check("verify-email -> 200 verified", vr.status_code == 200 and vr.json()["status"] == "verified", vr.text)

    # me() now reports verified.
    h = {"Authorization": f"Bearer {r['token']}"}
    me = c.get("/api/auth/me", headers=h).json()
    check("me() reflects email_verified=true", me["user"]["email_verified"] is True, str(me["user"]))


def test_verify_token_single_use_and_bad_token():
    print("token single-use + invalid token")
    c = _client()
    link = _register(c, "v2@test.com").json()["dev_verify_link"]
    tok = _tok(link)
    check("first use ok", c.post("/api/auth/verify-email", json={"token": tok}).status_code == 200)
    check("reuse rejected (400)", c.post("/api/auth/verify-email", json={"token": tok}).status_code == 400)
    check("garbage token rejected (400)",
          c.post("/api/auth/verify-email", json={"token": "not-a-real-token"}).status_code == 400)


def test_token_stored_hashed():
    print("tokens stored hashed, not in clear text")
    c = _client()
    link = _register(c, "v3@test.com").json()["dev_verify_link"]
    tok = _tok(link)
    with main.db() as conn:
        rows = [dict(x) for x in conn.execute("SELECT token_hash FROM auth_tokens").fetchall()]
    check("token table holds no raw token", all(tok not in row["token_hash"] for row in rows), str(rows))
    check("hash is sha256 of raw", any(row["token_hash"] == authlib._hash_token(tok) for row in rows))


def test_upgrade_requires_verified():
    print("premium upgrade gated on verification")
    c = _client()
    r = _register(c, "v4@test.com").json()
    h = {"Authorization": f"Bearer {r['token']}"}
    check("unverified upgrade -> 403", c.post("/api/plan/upgrade", headers=h).status_code == 403)
    # Verify then upgrade.
    c.post("/api/auth/verify-email", json={"token": _tok(r["dev_verify_link"])})
    check("verified upgrade -> 200", c.post("/api/plan/upgrade", headers=h).status_code == 200)


def test_password_reset_flow():
    print("password reset flow")
    c = _client()
    _register(c, "v5@test.com", pw="oldpass1")
    rr = c.post("/api/auth/request-password-reset", json={"email": "v5@test.com"}).json()
    check("reset request generic 200 message", "if an account exists" in rr["message"].lower())
    link = rr.get("dev_reset_link")
    check("dev reset link present (?reset=)", bool(link) and "reset=" in link, str(link))

    # Old session exists; resetting must invalidate it.
    login_old = c.post("/api/auth/login", json={"email": "v5@test.com", "password": "oldpass1"})
    old_token = login_old.json()["token"]
    res = c.post("/api/auth/reset-password", json={"token": _tok(link), "new_password": "newpass1"})
    check("reset-password -> 200", res.status_code == 200, res.text)
    check("old sessions invalidated (>=1)", res.json()["sessions_invalidated"] >= 1, res.text)

    check("old session token now rejected",
          c.get("/api/auth/me", headers={"Authorization": f"Bearer {old_token}"}).status_code == 401)
    check("old password no longer works",
          c.post("/api/auth/login", json={"email": "v5@test.com", "password": "oldpass1"}).status_code == 401)
    check("new password works",
          c.post("/api/auth/login", json={"email": "v5@test.com", "password": "newpass1"}).status_code == 200)


def test_reset_request_no_account_enumeration():
    print("reset request does not leak account existence")
    c = _client()
    r1 = c.post("/api/auth/request-password-reset", json={"email": "nobody@test.com"})
    check("unknown email still 200", r1.status_code == 200)
    check("no reset link for unknown email", r1.json().get("dev_reset_link") is None, r1.text)


def test_reset_token_purpose_isolation():
    print("verify token can't be used as reset token (purpose isolation)")
    c = _client()
    link = _register(c, "v6@test.com").json()["dev_verify_link"]
    verify_tok = _tok(link)
    # A verify-purpose token must NOT be accepted by reset-password.
    res = c.post("/api/auth/reset-password", json={"token": verify_tok, "new_password": "whatever1"})
    check("verify token rejected by reset endpoint (400)", res.status_code == 400, res.text)


def main_run():
    print("=" * 60)
    print("ACCOUNT RECOVERY & VERIFICATION — verification")
    print("=" * 60)
    test_register_issues_unverified_and_verifies()
    test_verify_token_single_use_and_bad_token()
    test_token_stored_hashed()
    test_upgrade_requires_verified()
    test_password_reset_flow()
    test_reset_request_no_account_enumeration()
    test_reset_token_purpose_isolation()
    print("-" * 60)
    print(f"{_passed} passed, {_failed} failed")
    try:
        os.unlink(_tmp.name)
    except OSError:
        pass
    return 1 if _failed else 0


if __name__ == "__main__":
    sys.exit(main_run())

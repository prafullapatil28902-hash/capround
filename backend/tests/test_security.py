"""
Security-hardening verification: CORS config, rate limiting, admin lockdown,
session handling and the demo-upgrade gate.

Plain-stdlib runner (no pytest), matching tests/test_isolation.py:

    py -m tests.test_security        (from backend/)

Runs against a throwaway temp DB so the real cap.db is never touched. Config is
read at import time, so env vars are set BEFORE the app modules are imported.
"""
from __future__ import annotations

import importlib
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
os.environ["CAP_RL_LOGIN"] = "3/60"   # tight so the throttle test is fast

from fastapi.testclient import TestClient   # noqa: E402

from app import config as cfg               # noqa: E402
from app import auth as authlib             # noqa: E402
import app.ratelimit as ratelimit           # noqa: E402
import main                                 # noqa: E402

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


def _fresh_client() -> TestClient:
    main.init_db()
    ratelimit.reset()
    return TestClient(main.app)


def _register(c, email="u@test.com", pw="secret123"):
    return c.post("/api/auth/register", json={"email": email, "password": pw, "name": "U"})


# ---------------------------------------------------------------------------
def test_admin_lockdown():
    print("admin lockdown")
    c = _fresh_client()
    check("anon GET /api/admin/overview -> 401", c.get("/api/admin/overview").status_code == 401)
    check("anon DELETE /api/data -> 401", c.delete("/api/data").status_code == 401)
    check("anon GET /api/debug -> 401", c.get("/api/debug").status_code == 401)

    token = _register(c).json()["token"]
    h = {"Authorization": f"Bearer {token}"}
    check("non-admin /api/admin/overview -> 403", c.get("/api/admin/overview", headers=h).status_code == 403)
    check("non-admin DELETE /api/data -> 403", c.delete("/api/data", headers=h).status_code == 403)

    with main.db() as conn:
        authlib.set_role(conn, "u@test.com", "admin")
    token2 = c.post("/api/auth/login", json={"email": "u@test.com", "password": "secret123"}).json()["token"]
    h2 = {"Authorization": f"Bearer {token2}"}
    check("admin /api/admin/overview -> 200", c.get("/api/admin/overview", headers=h2).status_code == 200)


def test_login_rate_limit():
    print("login rate limiting (CAP_RL_LOGIN=3/60)")
    c = _fresh_client()
    _register(c)
    codes = [c.post("/api/auth/login", json={"email": "u@test.com", "password": "wrong"}).status_code
             for _ in range(4)]
    check("first 3 attempts hit auth (401)", codes[:3] == [401, 401, 401], str(codes))
    check("4th attempt throttled (429)", codes[3] == 429, str(codes))


def test_cors_restricted():
    print("CORS restricted to configured origin")
    c = _fresh_client()
    r = c.options("/api/stats", headers={"Origin": "http://localhost:3020",
                                         "Access-Control-Request-Method": "GET"})
    check("allowed origin echoed", r.headers.get("access-control-allow-origin") == "http://localhost:3020")
    r2 = c.options("/api/stats", headers={"Origin": "http://evil.example.com",
                                          "Access-Control-Request-Method": "GET"})
    acao = r2.headers.get("access-control-allow-origin")
    check("evil origin not allowed / not wildcard", acao not in ("*", "http://evil.example.com"), repr(acao))


def test_expired_session():
    print("expired session rejected")
    c = _fresh_client()
    token = _register(c, email="exp@test.com").json()["token"]
    with main.db() as conn:
        conn.execute("UPDATE sessions SET expires_at=? WHERE token=?",
                     ("2000-01-01T00:00:00", token))
    h = {"Authorization": f"Bearer {token}"}
    check("/api/auth/me with expired token -> 401", c.get("/api/auth/me", headers=h).status_code == 401)


def test_demo_upgrade_gate():
    print("demo-upgrade gate (config)")
    # ON in the current dev config. (Upgrade also requires a verified email —
    # mark it verified here so this test isolates the demo-gate behaviour.)
    c = _fresh_client()
    token = _register(c, email="dg@test.com").json()["token"]
    h = {"Authorization": f"Bearer {token}"}
    with main.db() as conn:
        uid = authlib.user_by_email(conn, "dg@test.com")["id"]
        authlib.set_email_verified(conn, uid)
    check("upgrade allowed when ALLOW_DEMO_UPGRADE on -> 200",
          c.post("/api/plan/upgrade", headers=h).status_code == 200)

    # Flip OFF and reload config + main.
    os.environ["CAP_ALLOW_DEMO_UPGRADE"] = "0"
    importlib.reload(cfg)
    importlib.reload(main)
    c2 = _fresh_client()
    token2 = _register(c2, email="dg2@test.com").json()["token"]
    h2 = {"Authorization": f"Bearer {token2}"}
    check("upgrade blocked when off -> 403", c2.post("/api/plan/upgrade", headers=h2).status_code == 403)
    # restore
    os.environ["CAP_ALLOW_DEMO_UPGRADE"] = "1"
    importlib.reload(cfg)
    importlib.reload(main)


def test_production_config_guard():
    print("production config guard (validate)")
    os.environ["CAP_ENV"] = "production"
    os.environ["CAP_ALLOWED_ORIGINS"] = "*"
    importlib.reload(cfg)
    raised = False
    try:
        cfg.validate()
    except RuntimeError:
        raised = True
    check("production + wildcard origin -> RuntimeError", raised)

    os.environ["CAP_ALLOWED_ORIGINS"] = ""
    importlib.reload(cfg)
    raised2 = False
    try:
        cfg.validate()
    except RuntimeError:
        raised2 = True
    check("production + empty origins -> RuntimeError", raised2)

    # restore dev config
    os.environ["CAP_ENV"] = "development"
    os.environ["CAP_ALLOWED_ORIGINS"] = "http://localhost:3020"
    importlib.reload(cfg)
    importlib.reload(main)


def main_run():
    print("=" * 60)
    print("SECURITY HARDENING — verification")
    print("=" * 60)
    test_admin_lockdown()
    test_login_rate_limit()
    test_cors_restricted()
    test_expired_session()
    test_demo_upgrade_gate()
    test_production_config_guard()
    print("-" * 60)
    print(f"{_passed} passed, {_failed} failed")
    try:
        os.unlink(_tmp.name)
    except OSError:
        pass
    return 1 if _failed else 0


if __name__ == "__main__":
    sys.exit(main_run())

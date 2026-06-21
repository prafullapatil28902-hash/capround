"""
Manual Payment Workflow verification suite.

Plain-stdlib runner (no pytest):

    py -m tests.test_payments        (from backend/)

Covers: QR/info, UTR validation, verified-email gate, submit -> pending,
one-pending-at-a-time, admin queue, screenshot upload+serve, approve (manual
Premium activation + expiry assignment), reject (+ resubmit), admin-only access.
Runs against a throwaway temp DB + temp payments dir.
"""
from __future__ import annotations

import os
import sys
import tempfile

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False); _tmp.close()
_shots = tempfile.mkdtemp(prefix="cap_shots_")
os.environ["CAP_DB_PATH"] = _tmp.name
os.environ["CAP_ENV"] = "development"
os.environ["CAP_ALLOWED_ORIGINS"] = "http://localhost:3020"
os.environ["CAP_PAYMENTS_DIR"] = _shots
os.environ["CAP_PREMIUM_PRICE"] = "199"
os.environ["CAP_PREMIUM_DAYS"] = "30"

from fastapi.testclient import TestClient   # noqa: E402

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


def _client() -> TestClient:
    main.init_db()
    ratelimit.reset()
    return TestClient(main.app)


def _verified_user(c, email, admin=False):
    """Register, verify the email, and return the bearer token."""
    r = c.post("/api/auth/register", json={"email": email, "password": "secret123", "name": email.split("@")[0]}).json()
    with main.db() as conn:
        uid = authlib.user_by_email(conn, email)["id"]
        authlib.set_email_verified(conn, uid)
        if admin:
            authlib.set_role(conn, email, "admin")
    # Re-login so the session reflects verified + role.
    return c.post("/api/auth/login", json={"email": email, "password": "secret123"}).json()["token"]


def _h(t):
    return {"Authorization": f"Bearer {t}"}


# ---------------------------------------------------------------------------
def test_payment_info_and_qr():
    print("payment info + QR")
    c = _client()
    t = _verified_user(c, "p1@test.com")
    info = c.get("/api/payment/info", headers=_h(t)).json()
    check("info has UPI id + amount", info["upi_id"] and info["amount"] == 199, str(info)[:120])
    check("info lists instructions", len(info["instructions"]) >= 3)
    qr = c.get("/api/payment/qr.svg")
    check("qr.svg returns SVG", qr.status_code == 200 and qr.headers["content-type"].startswith("image/svg"), qr.headers.get("content-type"))
    check("qr body is an svg", b"<svg" in qr.content or b"<?xml" in qr.content)


def test_verification_gate_on_submit():
    print("unverified user cannot submit a payment")
    c = _client()
    # register WITHOUT verifying
    tok = c.post("/api/auth/register", json={"email": "p2@test.com", "password": "secret123"}).json()["token"]
    r = c.post("/api/payment/submit", headers=_h(tok), data={"utr": "412345678901", "note": ""})
    check("unverified submit -> 403", r.status_code == 403, r.text)


def test_utr_validation_and_submit():
    print("UTR validation + submit -> pending")
    c = _client()
    t = _verified_user(c, "p3@test.com")
    bad = c.post("/api/payment/submit", headers=_h(t), data={"utr": "short", "note": ""})
    check("invalid UTR -> 400", bad.status_code == 400, bad.text)
    ok = c.post("/api/payment/submit", headers=_h(t), data={"utr": "412345678901", "note": "paid via gpay"})
    check("valid submit -> 200 pending", ok.status_code == 200 and ok.json()["request"]["status"] == "pending", ok.text)
    # one pending at a time
    dup = c.post("/api/payment/submit", headers=_h(t), data={"utr": "999999999999", "note": ""})
    check("second submit while pending -> 409", dup.status_code == 409, dup.text)


def test_screenshot_upload_and_admin_serve():
    print("screenshot upload + admin-only serve")
    c = _client()
    t = _verified_user(c, "p4@test.com")
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 64   # minimal PNG-ish bytes
    r = c.post("/api/payment/submit", headers=_h(t),
               data={"utr": "412300000001", "note": ""},
               files={"screenshot": ("receipt.png", png, "image/png")})
    check("submit with screenshot -> 200", r.status_code == 200, r.text)
    rid = r.json()["request"]["id"]
    check("screenshot stored on disk", bool(r.json()["request"]["screenshot_path"]) and os.path.exists(r.json()["request"]["screenshot_path"]))

    # anonymous can't fetch the screenshot
    check("screenshot requires admin (401)", c.get(f"/api/admin/payments/{rid}/screenshot").status_code == 401)
    admin = _verified_user(c, "admin4@test.com", admin=True)
    shot = c.get(f"/api/admin/payments/{rid}/screenshot", headers=_h(admin))
    check("admin can fetch screenshot bytes", shot.status_code == 200 and shot.content == png, shot.status_code)


def test_admin_queue_and_approve_activates_premium():
    print("admin queue + approve -> manual Premium activation + expiry")
    c = _client()
    t = _verified_user(c, "p5@test.com")
    admin = _verified_user(c, "admin5@test.com", admin=True)
    c.post("/api/payment/submit", headers=_h(t), data={"utr": "412355555555", "note": ""})

    # non-admin can't see the queue
    check("queue requires admin (403)", c.get("/api/admin/payments", headers=_h(t)).status_code == 403)
    q = c.get("/api/admin/payments", headers=_h(admin)).json()
    mine = [r for r in q["requests"] if r["user_email"] == "p5@test.com" and r["status"] == "pending"]
    check("queue shows this user's pending request w/ email", q["counts"]["pending"] >= 1 and len(mine) == 1, str(q["counts"]))
    rid = mine[0]["id"]

    ap = c.post(f"/api/admin/payments/{rid}/approve", headers=_h(admin), json={"premium_days": 30})
    check("approve -> 200", ap.status_code == 200, ap.text)
    check("approve assigns an expiry date", bool(ap.json()["plan"]["plan_expires_at"]), ap.text)

    # user is now Premium
    me = c.get("/api/auth/me", headers=_h(t)).json()
    check("user plan is premium after approval", me["plan"]["plan"] == "premium", str(me["plan"]))
    # premium gate now passes: exports allowed
    prof = {"admission_type": "First Year Engineering", "percentile": 95, "category": "OPEN"}
    pdf = c.post("/api/report/pdf", headers=_h(t), json=prof)
    check("approved user can export PDF (200)", pdf.status_code == 200, pdf.status_code)

    # re-approve is rejected (already approved)
    check("re-approve -> 400", c.post(f"/api/admin/payments/{rid}/approve", headers=_h(admin), json={}).status_code == 400)


def test_reject_then_resubmit():
    print("reject (with reason) + allow resubmit")
    c = _client()
    t = _verified_user(c, "p6@test.com")
    admin = _verified_user(c, "admin6@test.com", admin=True)
    rid = c.post("/api/payment/submit", headers=_h(t), data={"utr": "412366666666", "note": ""}).json()["request"]["id"]

    bad = c.post(f"/api/admin/payments/{rid}/reject", headers=_h(admin), json={"reason": ""})
    check("reject without reason -> 422", bad.status_code == 422, bad.status_code)
    rj = c.post(f"/api/admin/payments/{rid}/reject", headers=_h(admin), json={"reason": "UTR not found in our account"})
    check("reject -> 200", rj.status_code == 200, rj.text)

    me = c.get("/api/auth/me", headers=_h(t)).json()
    check("user still free after rejection", me["plan"]["plan"] == "free", str(me["plan"]))
    # can resubmit after rejection (no pending blocker)
    re = c.post("/api/payment/submit", headers=_h(t), data={"utr": "412377777777", "note": "re-paid"})
    check("resubmit after rejection -> 200", re.status_code == 200, re.text)


def main_run():
    print("=" * 60)
    print("MANUAL PAYMENT WORKFLOW — verification")
    print("=" * 60)
    test_payment_info_and_qr()
    test_verification_gate_on_submit()
    test_utr_validation_and_submit()
    test_screenshot_upload_and_admin_serve()
    test_admin_queue_and_approve_activates_premium()
    test_reject_then_resubmit()
    print("-" * 60)
    print(f"{_passed} passed, {_failed} failed")
    try:
        os.unlink(_tmp.name)
    except OSError:
        pass
    return 1 if _failed else 0


if __name__ == "__main__":
    sys.exit(main_run())

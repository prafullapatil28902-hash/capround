"""
Manual payment workflow (Google Pay / UPI) — no payment gateway.

A user pays the configured UPI ID (rendered as a Google Pay QR), then submits the
UTR/reference number and an optional screenshot. The request lands in an admin
review queue; an admin approves it to activate Premium for ``premium_days`` (or
rejects it with a reason). Nothing here processes money automatically.

The QR is generated with reportlab (already a dependency) as an SVG, so there is
no new package and no binary/native requirement.
"""
from __future__ import annotations

import os
import re
from datetime import datetime
from urllib.parse import quote

from . import config
from . import plans as planlib

ALLOWED_EXT = {".png", ".jpg", ".jpeg", ".webp"}
_UTR_RE = re.compile(r"^[A-Za-z0-9]{8,30}$")


# ---------------------------------------------------------------------------
# Google Pay / UPI QR
# ---------------------------------------------------------------------------
def upi_uri(amount: float | None = None, note: str = "CAP Premium") -> str:
    """Build a UPI deep-link that Google Pay / any UPI app can open from a QR."""
    amt = config.PREMIUM_PRICE if amount is None else amount
    return (f"upi://pay?pa={quote(config.UPI_ID)}&pn={quote(config.PAYEE_NAME)}"
            f"&am={amt}&cu=INR&tn={quote(note)}")


def qr_svg(amount: float | None = None) -> str:
    """Render the UPI URI as an SVG QR code (dependency-free via reportlab)."""
    from reportlab.graphics.barcode import qr
    from reportlab.graphics.shapes import Drawing
    from reportlab.graphics import renderSVG

    widget = qr.QrCodeWidget(upi_uri(amount))
    bounds = widget.getBounds()
    w, h = bounds[2] - bounds[0], bounds[3] - bounds[1]
    size = 220
    d = Drawing(size, size, transform=[size / w, 0, 0, size / h, 0, 0])
    d.add(widget)
    return renderSVG.drawToString(d)


def payment_info() -> dict:
    """Non-secret payment details for the upgrade page."""
    return {
        "upi_id": config.UPI_ID,
        "payee_name": config.PAYEE_NAME,
        "amount": config.PREMIUM_PRICE,
        "currency": "INR",
        "premium_days": config.PREMIUM_DAYS,
        "instructions": [
            f"Open Google Pay (or any UPI app) and scan the QR, or pay the UPI ID {config.UPI_ID}.",
            f"Pay exactly Rs. {config.PREMIUM_PRICE} to {config.PAYEE_NAME}.",
            "Copy the UTR / transaction reference number from your payment receipt.",
            "Enter the UTR below and attach a screenshot of the successful payment.",
            "Submit — an admin verifies it and activates Premium, usually within a few hours.",
        ],
    }


# ---------------------------------------------------------------------------
# validation + screenshot storage
# ---------------------------------------------------------------------------
def valid_utr(utr: str) -> bool:
    return bool(utr) and bool(_UTR_RE.match(utr.strip()))


def _save_screenshot(req_id: int, filename: str, data: bytes) -> tuple[str, str]:
    """Persist a screenshot to uploads/payments and return (rel_path, orig_name).
    Raises ValueError on bad extension or oversize file."""
    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in ALLOWED_EXT:
        raise ValueError(f"Unsupported image type '{ext or 'unknown'}'. Use PNG, JPG or WEBP.")
    if len(data) > config.MAX_SCREENSHOT_BYTES:
        raise ValueError("Screenshot is too large (max 5 MB).")
    os.makedirs(config.PAYMENTS_DIR, exist_ok=True)
    safe = f"pay_{req_id}{ext}"
    path = os.path.join(config.PAYMENTS_DIR, safe)
    with open(path, "wb") as f:
        f.write(data)
    return path, (filename or safe)


# ---------------------------------------------------------------------------
# request lifecycle
# ---------------------------------------------------------------------------
def has_pending(conn, user_id: int) -> bool:
    return conn.execute(
        "SELECT 1 FROM payment_requests WHERE user_id=? AND status='pending'",
        (user_id,)).fetchone() is not None


def create_request(conn, user_id: int, utr: str, note: str | None,
                   screenshot: tuple[str, bytes] | None) -> dict:
    """Create a pending payment request. ``screenshot`` is (filename, bytes)."""
    cur = conn.execute(
        "INSERT INTO payment_requests (user_id, plan, amount, utr, note, status, premium_days) "
        "VALUES (?,?,?,?,?, 'pending', ?)",
        (user_id, "premium", config.PREMIUM_PRICE, utr.strip(),
         (note or "").strip() or None, config.PREMIUM_DAYS))
    req_id = cur.lastrowid
    if screenshot is not None:
        fname, data = screenshot
        rel, orig = _save_screenshot(req_id, fname, data)
        conn.execute(
            "UPDATE payment_requests SET screenshot_path=?, screenshot_name=? WHERE id=?",
            (rel, orig, req_id))
    return get_request(conn, req_id)


def get_request(conn, req_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM payment_requests WHERE id=?", (req_id,)).fetchone()
    return dict(row) if row else None


def list_for_user(conn, user_id: int) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT * FROM payment_requests WHERE user_id=? ORDER BY id DESC", (user_id,))]


def latest_for_user(conn, user_id: int) -> dict | None:
    row = conn.execute(
        "SELECT * FROM payment_requests WHERE user_id=? ORDER BY id DESC LIMIT 1",
        (user_id,)).fetchone()
    return dict(row) if row else None


def admin_list(conn, status: str | None = None, limit: int = 200) -> list[dict]:
    """Payment requests joined with the requester's email/name for the review
    queue. Pending first, then most recent."""
    sql = ("SELECT p.*, u.email AS user_email, u.name AS user_name "
           "FROM payment_requests p JOIN users u ON u.id = p.user_id ")
    args: list = []
    if status:
        sql += "WHERE p.status=? "
        args.append(status)
    sql += ("ORDER BY CASE p.status WHEN 'pending' THEN 0 ELSE 1 END, p.id DESC LIMIT ?")
    args.append(limit)
    return [dict(r) for r in conn.execute(sql, args)]


def counts(conn) -> dict:
    rows = conn.execute(
        "SELECT status, COUNT(*) c FROM payment_requests GROUP BY status").fetchall()
    out = {"pending": 0, "approved": 0, "rejected": 0}
    for r in rows:
        out[r["status"]] = r["c"]
    return out


def approve(conn, req_id: int, reviewer_id: int, premium_days: int | None = None,
            note: str | None = None) -> dict:
    """Approve a pending request: mark it approved and activate Premium for the
    user (manual activation + expiry assignment via plans.set_plan)."""
    req = get_request(conn, req_id)
    if not req:
        raise ValueError("Payment request not found.")
    if req["status"] != "pending":
        raise ValueError(f"Request already {req['status']}.")
    days = int(premium_days) if premium_days else (req["premium_days"] or config.PREMIUM_DAYS)
    conn.execute(
        "UPDATE payment_requests SET status='approved', reviewer_id=?, review_note=?, "
        "premium_days=?, reviewed_at=? WHERE id=?",
        (reviewer_id, (note or "").strip() or None, days,
         datetime.utcnow().isoformat(), req_id))
    info = planlib.set_plan(conn, req["user_id"], "premium", days)   # sets plan_expires_at
    planlib.log_usage(conn, req["user_id"], "premium", "payment_approved",
                      f"utr={req['utr']} days={days}")
    return {"request": get_request(conn, req_id), "plan": info}


def reject(conn, req_id: int, reviewer_id: int, reason: str) -> dict:
    req = get_request(conn, req_id)
    if not req:
        raise ValueError("Payment request not found.")
    if req["status"] != "pending":
        raise ValueError(f"Request already {req['status']}.")
    conn.execute(
        "UPDATE payment_requests SET status='rejected', reviewer_id=?, review_note=?, "
        "reviewed_at=? WHERE id=?",
        (reviewer_id, (reason or "").strip() or "Rejected", datetime.utcnow().isoformat(), req_id))
    planlib.log_usage(conn, req["user_id"], "free", "payment_rejected", reason or "")
    return {"request": get_request(conn, req_id)}

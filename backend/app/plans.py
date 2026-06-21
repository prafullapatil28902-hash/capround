"""
Subscription plans + feature gating (architecture only — NO payment gateway).

Two plans: free and premium. The capability matrix here is the single source of
truth for gating predictions, exports and historical-cutoff access. Plan expiry,
profile locking and usage tracking are wired so a real payment gateway can later
flip `users.plan`/`plan_expires_at` without touching gating logic.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta

PLANS = {
    "free": {
        "label": "Free",
        "result_limit": 10,        # only the top 10 matches are returned
        "historical_cutoffs": False,
        "pdf_export": False,
        "excel_export": False,
    },
    "premium": {
        "label": "Premium",
        "result_limit": None,      # full results
        "historical_cutoffs": True,
        "pdf_export": True,
        "excel_export": True,
    },
}
PREMIUM_DAYS = 30


def effective_plan(user: dict | None) -> str:
    """Resolve the ACTIVE plan, honouring expiry. Anonymous => free."""
    if not user:
        return "free"
    plan = (user.get("plan") or "free").lower()
    if plan != "premium":
        return "free"
    exp = user.get("plan_expires_at")
    if exp and exp < datetime.utcnow().isoformat():
        return "free"   # premium expired -> downgraded
    return "premium"


def caps(plan: str) -> dict:
    return PLANS.get(plan, PLANS["free"])


def locked_features(plan: str) -> list[str]:
    c = caps(plan)
    out = []
    if c["result_limit"] is not None:
        out.append("full_results")
    if not c["historical_cutoffs"]:
        out.append("historical_cutoffs")
    if not c["pdf_export"]:
        out.append("pdf_export")
    if not c["excel_export"]:
        out.append("excel_export")
    return out


# ---------------------------------------------------------------------------
# plan management (manual — payment gateway slots in here later)
# ---------------------------------------------------------------------------
def set_plan(conn, user_id: int, plan: str, days: int = PREMIUM_DAYS) -> dict:
    if plan == "premium":
        exp = (datetime.utcnow() + timedelta(days=days)).isoformat()
    else:
        exp = None
    conn.execute("UPDATE users SET plan=?, plan_expires_at=? WHERE id=?", (plan, exp, user_id))
    return {"plan": plan, "plan_expires_at": exp}


def user_plan_info(conn, user_id: int) -> dict:
    row = conn.execute("SELECT plan, plan_expires_at FROM users WHERE id=?", (user_id,)).fetchone()
    plan = effective_plan({"plan": row["plan"], "plan_expires_at": row["plan_expires_at"]}) if row else "free"
    return {"plan": plan, "stored_plan": row["plan"] if row else "free",
            "plan_expires_at": row["plan_expires_at"] if row else None,
            "capabilities": caps(plan)}


# ---------------------------------------------------------------------------
# usage tracking
# ---------------------------------------------------------------------------
def log_usage(conn, user_id: int | None, plan: str, action: str, detail: str = "") -> None:
    conn.execute("INSERT INTO usage_events (user_id, plan, action, detail) VALUES (?,?,?,?)",
                 (user_id, plan, action, detail))


def usage_summary(conn, user_id: int) -> dict:
    rows = conn.execute(
        "SELECT action, COUNT(*) c FROM usage_events WHERE user_id=? GROUP BY action", (user_id,)).fetchall()
    return {r["action"]: r["c"] for r in rows}


# ---------------------------------------------------------------------------
# profile locking (score/percentile immutable after a paid prediction)
# ---------------------------------------------------------------------------
LOCKABLE_FIELDS = ["percentile", "diploma_percentage", "cet_score"]


def lock_profile_scores(conn, user_id: int) -> None:
    """Lock score fields once a premium prediction has been generated."""
    row = conn.execute("SELECT id, locked FROM student_profiles WHERE user_id=?", (user_id,)).fetchone()
    if not row or row["locked"]:
        return
    conn.execute(
        "UPDATE student_profiles SET locked=1, locked_at=?, locked_fields=? WHERE user_id=?",
        (datetime.utcnow().isoformat(), json.dumps(LOCKABLE_FIELDS), user_id))


def profile_lock_state(conn, user_id: int) -> dict:
    row = conn.execute(
        "SELECT locked, locked_at, locked_fields FROM student_profiles WHERE user_id=?", (user_id,)).fetchone()
    if not row or not row["locked"]:
        return {"locked": False, "locked_fields": []}
    try:
        fields = json.loads(row["locked_fields"] or "[]")
    except Exception:
        fields = LOCKABLE_FIELDS
    return {"locked": True, "locked_at": row["locked_at"], "locked_fields": fields}

"""
Authentication + user accounts.

Password hashing uses stdlib PBKDF2-HMAC-SHA256 (no external deps). Sessions are
opaque tokens stored in the `sessions` table (survive restarts). Student profiles
are persisted per user as a JSON blob so a returning user resumes exactly where
they left off.

Note: this module never sees plaintext passwords beyond hashing/verifying them;
they are never logged or stored in clear text.
"""
from __future__ import annotations

import hashlib
import json
import secrets
from datetime import datetime, timedelta

from . import config

# Hashing cost and session lifetime are environment-driven (see app/config.py)
# so they can be tuned per deployment without code changes.
PBKDF2_ITERATIONS = config.PBKDF2_ITERATIONS
SESSION_DAYS = config.SESSION_DAYS


# ---------------------------------------------------------------------------
# password hashing
# ---------------------------------------------------------------------------
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters, salt_hex, hash_hex = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(),
                                 bytes.fromhex(salt_hex), int(iters))
        return secrets.compare_digest(dk.hex(), hash_hex)
    except Exception:
        return False


# ---------------------------------------------------------------------------
# users
# ---------------------------------------------------------------------------
def email_exists(conn, email: str) -> bool:
    return conn.execute("SELECT 1 FROM users WHERE lower(email)=lower(?)",
                        (email,)).fetchone() is not None


def create_user(conn, email: str, password: str, name: str | None) -> dict:
    cur = conn.execute(
        "INSERT INTO users (email, password_hash, name, role, plan) VALUES (?,?,?,?,?)",
        (email.strip(), hash_password(password), (name or "").strip() or None, "student", "free"),
    )
    return {"id": cur.lastrowid, "email": email.strip(), "name": name, "role": "student",
            "plan": "free", "plan_expires_at": None, "email_verified": False}


def authenticate(conn, email: str, password: str) -> dict | None:
    row = conn.execute(
        "SELECT id, email, password_hash, name, role, plan, plan_expires_at, email_verified "
        "FROM users WHERE lower(email)=lower(?)", (email,)).fetchone()
    if not row or not verify_password(password, row["password_hash"] or ""):
        return None
    return {"id": row["id"], "email": row["email"], "name": row["name"], "role": row["role"],
            "plan": row["plan"], "plan_expires_at": row["plan_expires_at"],
            "email_verified": bool(row["email_verified"])}


def user_by_email(conn, email: str) -> dict | None:
    row = conn.execute(
        "SELECT id, email, name, role, plan, plan_expires_at, email_verified "
        "FROM users WHERE lower(email)=lower(?)", (email,)).fetchone()
    if not row:
        return None
    return {"id": row["id"], "email": row["email"], "name": row["name"], "role": row["role"],
            "plan": row["plan"], "plan_expires_at": row["plan_expires_at"],
            "email_verified": bool(row["email_verified"])}


def update_password(conn, user_id: int, new_password: str) -> None:
    conn.execute("UPDATE users SET password_hash=? WHERE id=?",
                 (hash_password(new_password), user_id))


def set_email_verified(conn, user_id: int) -> None:
    conn.execute("UPDATE users SET email_verified=1, email_verified_at=? WHERE id=?",
                 (datetime.utcnow().isoformat(), user_id))


def delete_user_sessions(conn, user_id: int) -> int:
    """Invalidate every active session for a user (used after a password reset)."""
    cur = conn.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
    return cur.rowcount


# ---------------------------------------------------------------------------
# sessions
# ---------------------------------------------------------------------------
def create_session(conn, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    expires = (datetime.utcnow() + timedelta(days=SESSION_DAYS)).isoformat()
    conn.execute("INSERT INTO sessions (token, user_id, expires_at) VALUES (?,?,?)",
                 (token, user_id, expires))
    return token


def user_for_token(conn, token: str) -> dict | None:
    if not token:
        return None
    row = conn.execute(
        "SELECT u.id, u.email, u.name, u.role, u.plan, u.plan_expires_at, "
        "u.email_verified, s.expires_at "
        "FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token = ?",
        (token,)).fetchone()
    if not row:
        return None
    if row["expires_at"] and row["expires_at"] < datetime.utcnow().isoformat():
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        return None
    return {"id": row["id"], "email": row["email"], "name": row["name"], "role": row["role"],
            "plan": row["plan"], "plan_expires_at": row["plan_expires_at"],
            "email_verified": bool(row["email_verified"])}


def delete_session(conn, token: str) -> None:
    conn.execute("DELETE FROM sessions WHERE token = ?", (token,))


def purge_expired_sessions(conn) -> int:
    """Delete sessions whose expiry has passed. Called opportunistically at
    startup so stale tokens don't linger in the table indefinitely."""
    cur = conn.execute("DELETE FROM sessions WHERE expires_at IS NOT NULL AND expires_at < ?",
                       (datetime.utcnow().isoformat(),))
    return cur.rowcount


# ---------------------------------------------------------------------------
# roles (admin promotion is an out-of-band operation — see app/make_admin.py)
# ---------------------------------------------------------------------------
def set_role(conn, email: str, role: str) -> bool:
    cur = conn.execute("UPDATE users SET role=? WHERE lower(email)=lower(?)",
                       (role, email.strip()))
    return cur.rowcount > 0


# ---------------------------------------------------------------------------
# single-use tokens (email verification + password reset)
# ---------------------------------------------------------------------------
def _hash_token(raw: str) -> str:
    """SHA-256 of the raw token. Only the hash is persisted, so a DB leak can't
    be replayed against the verify/reset endpoints."""
    return hashlib.sha256(raw.encode()).hexdigest()


def issue_auth_token(conn, user_id: int, purpose: str, ttl_hours: int) -> str:
    """Create a fresh single-use token for (user, purpose) and return the RAW
    token (the only place it ever exists in clear text). Any prior unused tokens
    of the same purpose for this user are invalidated so only the latest works."""
    conn.execute(
        "DELETE FROM auth_tokens WHERE user_id=? AND purpose=? AND used_at IS NULL",
        (user_id, purpose))
    raw = secrets.token_urlsafe(32)
    expires = (datetime.utcnow() + timedelta(hours=ttl_hours)).isoformat()
    conn.execute(
        "INSERT INTO auth_tokens (user_id, purpose, token_hash, expires_at) VALUES (?,?,?,?)",
        (user_id, purpose, _hash_token(raw), expires))
    return raw


def consume_auth_token(conn, raw: str, purpose: str) -> int | None:
    """Validate a raw token for the given purpose. On success mark it used
    (single-use) and return the user_id; otherwise return None. Rejects unknown,
    wrong-purpose, already-used and expired tokens."""
    if not raw:
        return None
    row = conn.execute(
        "SELECT id, user_id, expires_at, used_at FROM auth_tokens "
        "WHERE token_hash=? AND purpose=?", (_hash_token(raw), purpose)).fetchone()
    if not row or row["used_at"]:
        return None
    if row["expires_at"] < datetime.utcnow().isoformat():
        return None
    conn.execute("UPDATE auth_tokens SET used_at=? WHERE id=?",
                 (datetime.utcnow().isoformat(), row["id"]))
    return row["user_id"]


def purge_expired_auth_tokens(conn) -> int:
    cur = conn.execute("DELETE FROM auth_tokens WHERE expires_at < ?",
                       (datetime.utcnow().isoformat(),))
    return cur.rowcount


# ---------------------------------------------------------------------------
# profile persistence (resume-where-you-left-off)
# ---------------------------------------------------------------------------
def save_profile(conn, user_id: int, profile: dict) -> None:
    blob = json.dumps(profile)
    existing = conn.execute("SELECT id FROM student_profiles WHERE user_id=?", (user_id,)).fetchone()
    cols = dict(
        user_id=user_id, name=profile.get("candidate_name"), mobile=profile.get("mobile"),
        email=profile.get("email"), gender=profile.get("gender"), category=profile.get("category"),
        sub_category=profile.get("sub_category"), home_university=profile.get("home_university"),
        region=profile.get("region"),
        minority=int(bool(profile.get("minority"))), tfws=int(bool(profile.get("tfws"))),
        defence=int(bool(profile.get("defence"))), pwd=int(bool(profile.get("pwd"))),
        ews=int(bool(profile.get("ews"))),
        percentile=profile.get("percentile"), cet_score=profile.get("cet_score"),
        diploma_percentage=profile.get("diploma_percentage"),
        admission_route=profile.get("admission_route"),
        selected_admission_type=profile.get("admission_type"),
        profile_json=blob, updated_at=datetime.utcnow().isoformat(),
    )
    if existing:
        sets = ", ".join(f"{k}=?" for k in cols if k != "user_id")
        conn.execute(f"UPDATE student_profiles SET {sets} WHERE user_id=?",
                     (*[v for k, v in cols.items() if k != "user_id"], user_id))
    else:
        keys = ", ".join(cols)
        conn.execute(f"INSERT INTO student_profiles ({keys}) VALUES ({','.join('?' * len(cols))})",
                     tuple(cols.values()))


def load_profile(conn, user_id: int) -> dict | None:
    row = conn.execute("SELECT profile_json FROM student_profiles WHERE user_id=?", (user_id,)).fetchone()
    if row and row["profile_json"]:
        try:
            return json.loads(row["profile_json"])
        except Exception:
            return None
    return None

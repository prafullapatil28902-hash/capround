"""
Central, environment-driven configuration for the CAP Admission Intelligence
Platform.

Everything that varies between a developer laptop and a public production
deployment is resolved here from environment variables — there are no secrets or
deployment-specific values hard-coded anywhere else in the backend.

Design goals
------------
* Zero external dependencies (no pydantic-settings / python-dotenv). A tiny
  optional ``.env`` loader is included so local development is convenient, but
  it is never required.
* Safe-by-default in production: a wildcard CORS origin or an enabled demo
  upgrade is silently allowed in development but refused/rejected in production.

Key environment variables
--------------------------
    CAP_ENV                 development | production   (default: development)
    CAP_DB_PATH             path to the SQLite file    (default: backend/cap.db)
    CAP_ALLOWED_ORIGINS     comma-separated origins for CORS
    CAP_TRUST_PROXY         1/0 — trust X-Forwarded-For for client IP
    CAP_SESSION_DAYS        session lifetime in days   (default: 30)
    CAP_PBKDF2_ITERATIONS   password-hash iterations   (default: 200000)
    CAP_ALLOW_DEMO_UPGRADE  1/0 — allow the no-payment self-upgrade endpoint
    CAP_RATE_LIMIT_ENABLED  1/0 — master switch for rate limiting
    CAP_RL_<BUCKET>         "count/seconds" override, e.g. CAP_RL_LOGIN=10/300
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


# ---------------------------------------------------------------------------
# Optional .env loader (no dependency). Loads KEY=VALUE lines from
# backend/.env if present, without overriding already-set process env vars.
# ---------------------------------------------------------------------------
def _load_dotenv() -> None:
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if not env_path.exists():
        return
    try:
        for raw in env_path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            key, val = key.strip(), val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val
    except Exception:
        # A malformed .env must never crash startup; real config still comes
        # from the actual process environment.
        pass


_load_dotenv()


def _bool(name: str, default: bool) -> bool:
    val = os.environ.get(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, "").strip())
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------------------
# Environment
# ---------------------------------------------------------------------------
ENV = os.environ.get("CAP_ENV", "development").strip().lower()
IS_PRODUCTION = ENV == "production"

# ---------------------------------------------------------------------------
# CORS — allowed origins
# ---------------------------------------------------------------------------
# Development default: the local Next.js dev server. Production MUST set
# CAP_ALLOWED_ORIGINS explicitly; a wildcard there is refused (see validate()).
_DEFAULT_DEV_ORIGINS = "http://localhost:3020,http://127.0.0.1:3020"


def _origins() -> list[str]:
    raw = os.environ.get("CAP_ALLOWED_ORIGINS")
    if raw is None:
        raw = "" if IS_PRODUCTION else _DEFAULT_DEV_ORIGINS
    return [o.strip() for o in raw.split(",") if o.strip()]


ALLOWED_ORIGINS = _origins()

# Trust a reverse proxy's X-Forwarded-For header for the real client IP.
# Required for accurate per-IP rate limiting once deployed behind nginx / a load
# balancer (and the Next.js rewrite proxy). Off by default so a spoofed header
# cannot influence limits on a directly-exposed dev server.
TRUST_PROXY = _bool("CAP_TRUST_PROXY", False)

# ---------------------------------------------------------------------------
# Sessions / password hashing
# ---------------------------------------------------------------------------
SESSION_DAYS = _int("CAP_SESSION_DAYS", 30)
PBKDF2_ITERATIONS = _int("CAP_PBKDF2_ITERATIONS", 200_000)

# ---------------------------------------------------------------------------
# Subscription — demo (no-payment) upgrade endpoint
# ---------------------------------------------------------------------------
# The /api/plan/upgrade placeholder grants Premium with no payment. Allowed in
# development/beta for testing; OFF by default in production so it cannot be used
# as a free-premium bypass before the real payment gateway ships.
ALLOW_DEMO_UPGRADE = _bool("CAP_ALLOW_DEMO_UPGRADE", not IS_PRODUCTION)

# ---------------------------------------------------------------------------
# Account recovery & email verification
# ---------------------------------------------------------------------------
# Base URL of the frontend — used to build verification / reset links in emails.
# Defaults to the first allowed origin, else the dev frontend.
APP_BASE_URL = os.environ.get(
    "CAP_APP_BASE_URL",
    (ALLOWED_ORIGINS[0] if ALLOWED_ORIGINS else "http://localhost:3020")).rstrip("/")

# Token lifetimes (hours). Verification links are long-lived; reset links short.
VERIFY_TOKEN_TTL_HOURS = _int("CAP_VERIFY_TTL_HOURS", 24)
RESET_TOKEN_TTL_HOURS = _int("CAP_RESET_TTL_HOURS", 1)

# Email delivery mode: "console" (print the message + link — the default for
# localhost / beta where no SMTP is configured) or "smtp" (stdlib smtplib).
EMAIL_MODE = os.environ.get("CAP_EMAIL_MODE", "console").strip().lower()
EMAIL_FROM = os.environ.get("CAP_EMAIL_FROM", "no-reply@cap.local")
SMTP_HOST = os.environ.get("CAP_SMTP_HOST", "")
SMTP_PORT = _int("CAP_SMTP_PORT", 587)
SMTP_USER = os.environ.get("CAP_SMTP_USER", "")
SMTP_PASSWORD = os.environ.get("CAP_SMTP_PASSWORD", "")
SMTP_STARTTLS = _bool("CAP_SMTP_STARTTLS", True)

# When true, API responses include the raw action link (verify / reset) so the
# flow is testable on a machine with no email. NEVER expose links in production —
# defaults off there. In console mode the link is also printed to the log.
EXPOSE_DEV_LINKS = _bool("CAP_EXPOSE_DEV_LINKS", not IS_PRODUCTION)

# ---------------------------------------------------------------------------
# Manual payment workflow (Google Pay / UPI — no payment gateway)
# ---------------------------------------------------------------------------
# Public beta collects Premium payments manually: the user pays the UPI ID below
# (shown as a Google Pay QR), submits the UTR/reference + an optional screenshot,
# and an admin approves it to activate Premium. NO automatic payment processing.
UPI_ID = os.environ.get("CAP_UPI_ID", "cap-admissions@okhdfcbank")
PAYEE_NAME = os.environ.get("CAP_PAYEE_NAME", "CAP Admission Platform")
PREMIUM_PRICE = _int("CAP_PREMIUM_PRICE", 199)        # INR
PREMIUM_DAYS = _int("CAP_PREMIUM_DAYS", 30)           # access granted on approval

# Where uploaded payment screenshots are stored (under backend/).
_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAYMENTS_DIR = os.environ.get(
    "CAP_PAYMENTS_DIR", os.path.join(_BACKEND_DIR, "uploads", "payments"))
MAX_SCREENSHOT_BYTES = _int("CAP_MAX_SCREENSHOT_KB", 5120) * 1024  # 5 MB default

# ---------------------------------------------------------------------------
# Rate limiting
# ---------------------------------------------------------------------------
RATE_LIMIT_ENABLED = _bool("CAP_RATE_LIMIT_ENABLED", True)

# Per-bucket defaults expressed as "max_requests/window_seconds", per client IP.
# Each is overridable via CAP_RL_<BUCKET> (e.g. CAP_RL_LOGIN=20/600).
_RL_DEFAULTS = {
    "login": "10/300",          # brute-force protection on credentials
    "register": "5/3600",       # throttle mass account creation
    "prediction": "30/60",      # the main analyze endpoint
    "pdf_export": "10/60",      # report generation is comparatively expensive
    "excel_export": "10/60",
    "verify_email": "20/3600",          # confirm a verification token
    "resend_verification": "5/3600",    # re-issue a verification email
    "password_reset_request": "5/3600", # ask for a reset link (per IP)
    "password_reset": "10/3600",        # submit a new password with a token
    "payment_submit": "10/3600",        # submit a manual payment for review
}


def _rl(bucket: str) -> tuple[int, int]:
    raw = os.environ.get(f"CAP_RL_{bucket.upper()}", _RL_DEFAULTS[bucket])
    try:
        count, _, window = raw.partition("/")
        return int(count), int(window)
    except (ValueError, AttributeError):
        count, window = _RL_DEFAULTS[bucket].split("/")
        return int(count), int(window)


RATE_LIMITS = {bucket: _rl(bucket) for bucket in _RL_DEFAULTS}


# ---------------------------------------------------------------------------
# Startup validation — fail fast on an unsafe production configuration
# ---------------------------------------------------------------------------
def validate() -> list[str]:
    """Return a list of human-readable warnings. In production, fatal
    misconfigurations raise RuntimeError instead of merely warning."""
    warnings: list[str] = []
    fatal: list[str] = []

    if IS_PRODUCTION:
        if not ALLOWED_ORIGINS:
            fatal.append(
                "CAP_ALLOWED_ORIGINS is empty in production — set the exact "
                "frontend origin(s), e.g. CAP_ALLOWED_ORIGINS=https://app.example.com")
        if "*" in ALLOWED_ORIGINS:
            fatal.append("Wildcard '*' CORS origin is not allowed in production.")
        if ALLOW_DEMO_UPGRADE:
            warnings.append(
                "CAP_ALLOW_DEMO_UPGRADE is ON in production — the no-payment "
                "upgrade endpoint is a free-premium bypass. Disable it.")
        if not RATE_LIMIT_ENABLED:
            warnings.append("Rate limiting is DISABLED in production.")
        if EXPOSE_DEV_LINKS:
            fatal.append(
                "CAP_EXPOSE_DEV_LINKS is ON in production — verification/reset "
                "links would be returned in API responses. Disable it.")
        if EMAIL_MODE == "console":
            warnings.append(
                "EMAIL_MODE=console in production — verification/reset emails "
                "are only logged, not delivered. Configure SMTP.")
    else:
        if "*" in ALLOWED_ORIGINS:
            warnings.append("Wildcard '*' CORS origin in use (development).")

    if fatal:
        raise RuntimeError(
            "Unsafe production configuration:\n  - " + "\n  - ".join(fatal))
    return warnings


def summary() -> dict:
    """Non-secret config snapshot (safe to log / expose to admins)."""
    return {
        "env": ENV,
        "allowed_origins": ALLOWED_ORIGINS,
        "trust_proxy": TRUST_PROXY,
        "session_days": SESSION_DAYS,
        "pbkdf2_iterations": PBKDF2_ITERATIONS,
        "allow_demo_upgrade": ALLOW_DEMO_UPGRADE,
        "upi_id": UPI_ID,
        "premium_price": PREMIUM_PRICE,
        "premium_days": PREMIUM_DAYS,
        "app_base_url": APP_BASE_URL,
        "email_mode": EMAIL_MODE,
        "expose_dev_links": EXPOSE_DEV_LINKS,
        "verify_ttl_hours": VERIFY_TOKEN_TTL_HOURS,
        "reset_ttl_hours": RESET_TOKEN_TTL_HOURS,
        "rate_limit_enabled": RATE_LIMIT_ENABLED,
        "rate_limits": {k: f"{c}/{w}s" for k, (c, w) in RATE_LIMITS.items()},
    }


def log_startup() -> None:
    try:
        warns = validate()
    except RuntimeError as e:
        print(f"[CONFIG][FATAL] {e}", file=sys.stderr)
        raise
    print(f"[CONFIG] env={ENV} origins={ALLOWED_ORIGINS or '(none)'} "
          f"rate_limit={'on' if RATE_LIMIT_ENABLED else 'off'} "
          f"demo_upgrade={'on' if ALLOW_DEMO_UPGRADE else 'off'}")
    for w in warns:
        print(f"[CONFIG][WARN] {w}", file=sys.stderr)

"""
Outbound email for account verification and password reset.

Two delivery modes (see app/config.EMAIL_MODE):

* ``console`` (default) — the message and its action link are printed to the
  server log. This is the realistic mode for localhost / beta, where no SMTP
  server is configured: an operator (or the dev-link in the API response) can
  follow the flow without a real mailbox.
* ``smtp`` — sent via stdlib ``smtplib`` using the CAP_SMTP_* settings. No
  third-party dependency is added.

Building links is centralised here so the frontend base URL (config.APP_BASE_URL)
is the single source of truth. The single-page frontend reads ?verify= / ?reset=
query params on load.
"""
from __future__ import annotations

import smtplib
import sys
from email.message import EmailMessage

from . import config


def verify_link(raw_token: str) -> str:
    return f"{config.APP_BASE_URL}/?verify={raw_token}"


def reset_link(raw_token: str) -> str:
    return f"{config.APP_BASE_URL}/?reset={raw_token}"


def _deliver(to: str, subject: str, body: str) -> None:
    if config.EMAIL_MODE == "smtp" and config.SMTP_HOST:
        _deliver_smtp(to, subject, body)
    else:
        _deliver_console(to, subject, body)


def _deliver_console(to: str, subject: str, body: str) -> None:
    # ASCII-only framing so this never raises on a cp1252 Windows console.
    block = ("\n" + "=" * 64 + f"\n[EMAIL -> {to}] {subject}\n" + "-" * 64
             + f"\n{body}\n" + "=" * 64 + "\n")
    try:
        print(block, flush=True)
    except UnicodeEncodeError:
        sys.stdout.buffer.write(block.encode("utf-8", "replace"))
        sys.stdout.flush()


def _deliver_smtp(to: str, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["From"] = config.EMAIL_FROM
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=15) as s:
        if config.SMTP_STARTTLS:
            s.starttls()
        if config.SMTP_USER:
            s.login(config.SMTP_USER, config.SMTP_PASSWORD)
        s.send_message(msg)


# ---------------------------------------------------------------------------
# message templates
# ---------------------------------------------------------------------------
def send_verification(to: str, raw_token: str, name: str | None = None) -> str:
    link = verify_link(raw_token)
    hours = config.VERIFY_TOKEN_TTL_HOURS
    body = (
        f"Hi {name or 'there'},\n\n"
        f"Welcome to the CAP Admission Intelligence Platform. Please confirm your "
        f"email address to unlock Premium upgrades:\n\n"
        f"    {link}\n\n"
        f"This link expires in {hours} hour(s). If you didn't create an account, "
        f"you can ignore this email.\n")
    _deliver(to, "Verify your email - CAP Admission Platform", body)
    return link


def send_password_reset(to: str, raw_token: str, name: str | None = None) -> str:
    link = reset_link(raw_token)
    hours = config.RESET_TOKEN_TTL_HOURS
    body = (
        f"Hi {name or 'there'},\n\n"
        f"We received a request to reset your CAP Admission Platform password. "
        f"Use the link below to choose a new one:\n\n"
        f"    {link}\n\n"
        f"This link expires in {hours} hour(s) and can be used once. If you "
        f"didn't request this, no action is needed — your password is unchanged.\n")
    _deliver(to, "Reset your password - CAP Admission Platform", body)
    return link

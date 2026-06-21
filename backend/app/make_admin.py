"""
Promote (or demote) a registered user to the ``admin`` role.

Admin endpoints (dataset management, ingestion, rebuild, destructive wipe,
profile-lock override) require an authenticated session whose user has
role='admin'. There is intentionally no self-service way to become an admin —
it is granted out-of-band by an operator with shell access to the server.

Usage (from the backend/ directory)::

    py -m app.make_admin admin@example.com            # promote to admin
    py -m app.make_admin admin@example.com --demote   # back to student
    py -m app.make_admin --list                       # list current admins
"""
from __future__ import annotations

import sys

from .database import db


def _list_admins() -> None:
    with db() as conn:
        rows = conn.execute(
            "SELECT email, name, role FROM users WHERE role='admin' ORDER BY email").fetchall()
    if not rows:
        print("No admin users.")
        return
    print("Admins:")
    for r in rows:
        print(f"  - {r['email']}  ({r['name'] or 'no name'})")


def main(argv: list[str]) -> int:
    if not argv or argv[0] in {"-h", "--help"}:
        print(__doc__)
        return 0
    if argv[0] == "--list":
        _list_admins()
        return 0

    email = argv[0]
    role = "student" if "--demote" in argv[1:] else "admin"

    from . import auth as authlib
    with db() as conn:
        ok = authlib.set_role(conn, email, role)
    if not ok:
        print(f"No user found with email '{email}'. Register the account first, "
              f"then promote it.", file=sys.stderr)
        return 1
    print(f"OK — '{email}' is now role='{role}'.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

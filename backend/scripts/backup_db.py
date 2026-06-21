"""
Consistent SQLite backup using the online backup API.

Unlike a plain file copy, sqlite3's ``Connection.backup`` produces a transaction-
consistent snapshot even while the app is running in WAL mode. Backups are
written to CAP_BACKUP_DIR (default: <db dir>/backups) and the most recent
CAP_BACKUP_KEEP (default 14) are retained.

Run (from backend/):
    py scripts/backup_db.py
Schedule it on the host (Railway cron / Render cron job / OS cron) for daily
snapshots — see DEPLOYMENT.md.
"""
from __future__ import annotations

import datetime
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.database import DB_PATH  # noqa: E402


def main() -> int:
    if not os.path.exists(DB_PATH):
        print(f"[backup] no database at {DB_PATH}", file=sys.stderr)
        return 1
    out_dir = os.environ.get("CAP_BACKUP_DIR", os.path.join(os.path.dirname(DB_PATH), "backups"))
    os.makedirs(out_dir, exist_ok=True)
    ts = datetime.datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    dest = os.path.join(out_dir, f"cap_{ts}.db")

    src = sqlite3.connect(DB_PATH)
    dst = sqlite3.connect(dest)
    try:
        with dst:
            src.backup(dst)          # online, consistent snapshot
    finally:
        dst.close()
        src.close()

    # prune old backups
    keep = int(os.environ.get("CAP_BACKUP_KEEP", "14"))
    backups = sorted(f for f in os.listdir(out_dir)
                     if f.startswith("cap_") and f.endswith(".db"))
    for f in backups[:-keep] if keep > 0 else []:
        os.remove(os.path.join(out_dir, f))

    size = os.path.getsize(dest)
    print(f"[backup] wrote {dest} ({size:,} bytes); retaining last {keep}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

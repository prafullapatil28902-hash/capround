"""
Restore the SQLite database from a backup produced by scripts/backup_db.py.

Safety: the current database is snapshotted to <backup dir>/pre_restore_*.db
before it is overwritten, so a restore is itself reversible.

Run (from backend/):
    py scripts/restore_db.py /path/to/cap_YYYYMMDD_HHMMSS.db
    py scripts/restore_db.py --latest          # restore newest backup in CAP_BACKUP_DIR

Stop the web service before restoring so no writer holds the DB.
"""
from __future__ import annotations

import datetime
import os
import shutil
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.database import DB_PATH  # noqa: E402


def _backup_dir() -> str:
    return os.environ.get("CAP_BACKUP_DIR", os.path.join(os.path.dirname(DB_PATH), "backups"))


def _latest() -> str | None:
    d = _backup_dir()
    if not os.path.isdir(d):
        return None
    files = sorted(f for f in os.listdir(d) if f.startswith("cap_") and f.endswith(".db"))
    return os.path.join(d, files[-1]) if files else None


def _is_valid_sqlite(path: str) -> bool:
    try:
        conn = sqlite3.connect(path)
        ok = conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        conn.close()
        return ok
    except Exception:
        return False


def main(argv: list[str]) -> int:
    if not argv or argv[0] in {"-h", "--help"}:
        print(__doc__)
        return 0
    src = _latest() if argv[0] == "--latest" else argv[0]
    if not src or not os.path.exists(src):
        print(f"[restore] backup not found: {src}", file=sys.stderr)
        return 1
    if not _is_valid_sqlite(src):
        print(f"[restore] {src} failed integrity_check — aborting", file=sys.stderr)
        return 1

    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    if os.path.exists(DB_PATH):
        d = _backup_dir()
        os.makedirs(d, exist_ok=True)
        ts = datetime.datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        safety = os.path.join(d, f"pre_restore_{ts}.db")
        shutil.copy2(DB_PATH, safety)
        print(f"[restore] current DB snapshotted to {safety}")
        # remove stale WAL/SHM so the restored file is authoritative
        for ext in ("-wal", "-shm"):
            p = DB_PATH + ext
            if os.path.exists(p):
                os.remove(p)

    shutil.copy2(src, DB_PATH)
    ok = _is_valid_sqlite(DB_PATH)
    print(f"[restore] restored {src} -> {DB_PATH} (integrity: {'ok' if ok else 'FAILED'})")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

"""
SQLite data layer for the CAP Admission Intelligence Platform.

Uses the Python stdlib ``sqlite3`` driver so the app runs with zero external
database services. All SQL is isolated in this module so a future swap to
PostgreSQL only touches this file (replace the connection factory + a handful
of dialect-specific clauses).

V2: adds an ``admission_type`` dimension (FE / DSE / PHARM / MBA / MCA), WAL
journaling + batch helpers for large ingests, and a lightweight migration so
existing databases gain new columns without losing data.
"""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from typing import Iterator, List, Tuple

DB_PATH = os.environ.get(
    "CAP_DB_PATH",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cap.db"),
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS institutes (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    college_code    TEXT UNIQUE NOT NULL,
    college_name    TEXT NOT NULL,
    city            TEXT,            -- raw_location (never overwritten)
    normalized_city TEXT,           -- clean canonical city for filters/dropdowns
    district        TEXT,
    college_type    TEXT,
    autonomous      INTEGER DEFAULT 0,
    naac_grade      TEXT
);

CREATE TABLE IF NOT EXISTS branches (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    branch_code  TEXT,
    branch_name  TEXT UNIQUE NOT NULL,
    degree       TEXT DEFAULT 'B.Tech'
);

CREATE TABLE IF NOT EXISTS cutoffs (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    academic_year     TEXT NOT NULL,
    admission_type    TEXT NOT NULL DEFAULT 'FE_ENGINEERING',  -- see app/admission_types.py
    round             TEXT NOT NULL,
    college_id        INTEGER NOT NULL,
    branch_id         INTEGER NOT NULL,
    branch_code       TEXT,            -- choice code (distinguishes programs sharing a branch name)
    category          TEXT NOT NULL,
    sub_category      TEXT,            -- Phase 2A: e.g. PWD/DEF/TFWS sub-bucket
    quota             TEXT,            -- Phase 2A: seat quota (state/AI/minority/...)
    gender            TEXT DEFAULT 'All',
    home_university   TEXT,            -- Phase 2A: home-university name (FE Eng)
    region            TEXT,            -- Phase 2A: region/zone
    hu_ohu            TEXT DEFAULT 'HU',
    cutoff_percentile REAL NOT NULL,
    cutoff_rank       INTEGER,         -- Phase 2A: merit rank (FE/pharmacy datasets)
    raw_seat_code     TEXT,            -- Phase 2A: original seat-type code from PDF
    source_file_id    INTEGER,         -- Phase 2A: -> ingestion_files(id)
    needs_review      INTEGER DEFAULT 0,
    FOREIGN KEY (college_id) REFERENCES institutes(id),
    FOREIGN KEY (branch_id)  REFERENCES branches(id),
    -- wide key: FE rows differ by program (branch_code), sub_category
    -- (PWD/DEF/TFWS/Orphan & their Reserved 'R' variants), quota AND the exact
    -- seat code (raw_seat_code) — so no distinct cutoff record can ever collide
    UNIQUE (academic_year, admission_type, round, college_id, branch_id, branch_code, category, sub_category, quota, gender, hu_ohu, raw_seat_code)
);

CREATE TABLE IF NOT EXISTS seat_matrix (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    academic_year  TEXT NOT NULL,
    admission_type TEXT NOT NULL DEFAULT 'FE_ENGINEERING',
    college_id     INTEGER NOT NULL,
    branch_id      INTEGER NOT NULL,
    seat_type      TEXT NOT NULL,
    seats          INTEGER DEFAULT 0,
    FOREIGN KEY (college_id) REFERENCES institutes(id),
    FOREIGN KEY (branch_id)  REFERENCES branches(id),
    UNIQUE (academic_year, admission_type, college_id, branch_id, seat_type)
);

-- ===================== Phase 2A: additive new tables =====================
-- Schema only. Auth/subscription/locking ENFORCEMENT is intentionally NOT
-- implemented in this phase; these tables just reserve the structure.

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    email         TEXT UNIQUE NOT NULL,
    password_hash TEXT,                       -- populated when auth ships (later phase)
    name          TEXT,
    role          TEXT DEFAULT 'student',     -- student | admin
    plan          TEXT DEFAULT 'free',        -- free | paid (future subscription)
    created_at    TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS student_profiles (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id                 INTEGER,          -- -> users(id) (nullable until auth)
    name                    TEXT,
    mobile                  TEXT,
    email                   TEXT,
    gender                  TEXT,
    category                TEXT,
    sub_category            TEXT,
    home_university         TEXT,
    region                  TEXT,
    minority                INTEGER DEFAULT 0,
    tfws                    INTEGER DEFAULT 0,
    defence                 INTEGER DEFAULT 0,
    pwd                     INTEGER DEFAULT 0,
    ews                     INTEGER DEFAULT 0,
    percentile              REAL,
    cet_score               REAL,
    diploma_percentage      REAL,
    diploma_college         TEXT,
    diploma_board           TEXT,
    diploma_branch          TEXT,
    diploma_year            TEXT,
    admission_route         TEXT,             -- MHT CET | All India (FE Engineering)
    selected_admission_type TEXT,             -- remembered admission type
    created_at              TEXT DEFAULT (datetime('now')),
    updated_at              TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS ingestion_files (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    filename        TEXT NOT NULL,
    admission_type  TEXT,
    academic_year   TEXT,
    detected_rounds TEXT,                     -- json list of rounds found
    status          TEXT DEFAULT 'pending',   -- pending | done | error
    rows_added      INTEGER DEFAULT 0,
    rows_updated    INTEGER DEFAULT 0,
    rows_skipped    INTEGER DEFAULT 0,
    rows_flagged    INTEGER DEFAULT 0,
    uploaded_at     TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS review_queue (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    source_file_id   INTEGER,                 -- -> ingestion_files(id)
    raw_row          TEXT,                    -- original ambiguous row/text
    reason           TEXT,                    -- why it was flagged
    suggested_values TEXT,                    -- json of best-guess fields
    status           TEXT DEFAULT 'pending',  -- pending | resolved | discarded
    created_at       TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (source_file_id) REFERENCES ingestion_files(id)
);

CREATE TABLE IF NOT EXISTS sessions (
    token       TEXT PRIMARY KEY,
    user_id     INTEGER NOT NULL,
    created_at  TEXT DEFAULT (datetime('now')),
    expires_at  TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

-- Single-use, expiring tokens for email verification and password reset.
-- Only the SHA-256 hash of the token is stored; the raw token lives solely in
-- the emailed link, so a DB leak cannot be used to verify/reset accounts.
CREATE TABLE IF NOT EXISTS auth_tokens (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    purpose     TEXT NOT NULL,            -- 'verify_email' | 'password_reset'
    token_hash  TEXT NOT NULL UNIQUE,     -- sha256 hex of the raw token
    expires_at  TEXT NOT NULL,
    used_at     TEXT,                     -- set once consumed (single-use)
    created_at  TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id)
);

-- Manual payment workflow (Google Pay / UPI). A user submits a payment for
-- review (UTR + optional screenshot); an admin approves it to activate Premium.
CREATE TABLE IF NOT EXISTS payment_requests (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL,
    plan            TEXT NOT NULL DEFAULT 'premium',
    amount          REAL,
    utr             TEXT NOT NULL,            -- UPI transaction ref / UTR number
    screenshot_path TEXT,                     -- stored file path (under uploads/payments)
    screenshot_name TEXT,                     -- original filename
    note            TEXT,                     -- optional note from the user
    status          TEXT NOT NULL DEFAULT 'pending',  -- pending | approved | rejected
    premium_days    INTEGER DEFAULT 30,       -- access granted on approval
    reviewer_id     INTEGER,                  -- admin who reviewed it
    review_note     TEXT,                     -- approval note / rejection reason
    created_at      TEXT DEFAULT (datetime('now')),
    reviewed_at     TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (reviewer_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS usage_events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER,                 -- null = anonymous
    plan       TEXT,                    -- plan at time of action
    action     TEXT NOT NULL,           -- prediction | pdf_export | excel_export | upgrade | ...
    detail     TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_usage_user ON usage_events (user_id, action);

"""

# Indexes are created AFTER migrations so they can reference newly-added columns.
INDEXES = """
CREATE INDEX IF NOT EXISTS idx_cutoffs_lookup
    ON cutoffs (admission_type, academic_year, category, hu_ohu, cutoff_percentile);
CREATE INDEX IF NOT EXISTS idx_cutoffs_college ON cutoffs (college_id);
CREATE INDEX IF NOT EXISTS idx_cutoffs_branch  ON cutoffs (branch_id);
CREATE INDEX IF NOT EXISTS idx_cutoffs_group
    ON cutoffs (admission_type, academic_year, category, college_id, branch_id, hu_ohu);
CREATE INDEX IF NOT EXISTS idx_auth_tokens_user ON auth_tokens (user_id, purpose);
CREATE INDEX IF NOT EXISTS idx_payments_status ON payment_requests (status, created_at);
CREATE INDEX IF NOT EXISTS idx_payments_user ON payment_requests (user_id);
"""

# Columns added after the original release: {table: [(name, ddl_type_default)]}
# Every entry is backward-compatible (nullable / defaulted) so existing rows are
# untouched. SQLite ALTER TABLE ADD COLUMN never rewrites existing data.
MIGRATIONS = {
    "cutoffs": [
        ("admission_type", "TEXT NOT NULL DEFAULT 'FE'"),
        # Phase 2A additive metadata (for future FE Engineering / FE Pharmacy):
        ("branch_code", "TEXT"),
        ("sub_category", "TEXT"),
        ("quota", "TEXT"),
        ("home_university", "TEXT"),
        ("region", "TEXT"),
        ("cutoff_rank", "INTEGER"),
        ("raw_seat_code", "TEXT"),
        ("source_file_id", "INTEGER"),
        ("needs_review", "INTEGER DEFAULT 0"),
    ],
    "seat_matrix": [("admission_type", "TEXT NOT NULL DEFAULT 'FE'")],
    "institutes": [("normalized_city", "TEXT")],
    "student_profiles": [
        ("profile_json", "TEXT"),                 # full saved profile blob
        ("locked", "INTEGER DEFAULT 0"),          # score/percentile locked after paid prediction
        ("locked_at", "TEXT"),
        ("locked_fields", "TEXT"),                # json list of locked field names
    ],
    "users": [
        ("plan_expires_at", "TEXT"),              # premium expiry (null = no expiry / free)
        ("email_verified", "INTEGER DEFAULT 0"),  # email-verification status
        ("email_verified_at", "TEXT"),
    ],
}


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    return conn


@contextmanager
def db() -> Iterator[sqlite3.Connection]:
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _migrate(conn: sqlite3.Connection) -> None:
    for table, cols in MIGRATIONS.items():
        existing = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
        if not existing:
            continue  # table not created yet; SCHEMA handles it
        for name, ddl in cols:
            if name not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")


def init_db() -> None:
    with db() as conn:
        conn.executescript(SCHEMA)   # tables only
        _migrate(conn)               # add any new columns to existing tables
        _migrate_admission_codes(conn)  # rename legacy admission codes
        _widen_cutoffs_unique(conn)  # widen UNIQUE to include sub_category + quota
        conn.executescript(INDEXES)  # (re)create indexes
    backfill_normalized_city()       # populate normalized_city for older rows


def _widen_cutoffs_unique(conn) -> None:
    """Rebuild cutoffs so the UNIQUE key includes sub_category + quota (needed for
    FE Engineering rows). Idempotent. DSE rows are copied VERBATIM (values
    unchanged) — only the table's constraint metadata changes."""
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='cutoffs'").fetchone()
    if not row:
        return
    ddl = row[0] or ""
    unique_part = ddl.split("UNIQUE", 1)[1] if "UNIQUE" in ddl else ""
    if "branch_code" in unique_part:
        return  # already at the latest (program + seat-code aware) unique key

    conn.executescript("""
        CREATE TABLE cutoffs_new (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            academic_year     TEXT NOT NULL,
            admission_type    TEXT NOT NULL DEFAULT 'FE_ENGINEERING',
            round             TEXT NOT NULL,
            college_id        INTEGER NOT NULL,
            branch_id         INTEGER NOT NULL,
            branch_code       TEXT,
            category          TEXT NOT NULL,
            sub_category      TEXT,
            quota             TEXT,
            gender            TEXT DEFAULT 'All',
            home_university   TEXT,
            region            TEXT,
            hu_ohu            TEXT DEFAULT 'HU',
            cutoff_percentile REAL NOT NULL,
            cutoff_rank       INTEGER,
            raw_seat_code     TEXT,
            source_file_id    INTEGER,
            needs_review      INTEGER DEFAULT 0,
            FOREIGN KEY (college_id) REFERENCES institutes(id),
            FOREIGN KEY (branch_id)  REFERENCES branches(id),
            UNIQUE (academic_year, admission_type, round, college_id, branch_id,
                    branch_code, category, sub_category, quota, gender, hu_ohu, raw_seat_code)
        );
        INSERT INTO cutoffs_new
            (id, academic_year, admission_type, round, college_id, branch_id, branch_code,
             category, sub_category, quota, gender, home_university, region,
             hu_ohu, cutoff_percentile, cutoff_rank, raw_seat_code,
             source_file_id, needs_review)
        SELECT
             id, academic_year, admission_type, round, college_id, branch_id, branch_code,
             category, sub_category, quota, gender, home_university, region,
             hu_ohu, cutoff_percentile, cutoff_rank, raw_seat_code,
             source_file_id, needs_review
        FROM cutoffs;
        DROP TABLE cutoffs;
        ALTER TABLE cutoffs_new RENAME TO cutoffs;
    """)


def _migrate_admission_codes(conn) -> None:
    """Rename legacy v2 admission codes (FE/DSE/PHARM) to the namespaced codes
    (FE_ENGINEERING/DSE_ENGINEERING/FE_PHARMACY). Idempotent."""
    from .admission_types import LEGACY_CODE_MAP
    for table in ("cutoffs", "seat_matrix"):
        cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
        if "admission_type" not in cols:
            continue
        for old, new in LEGACY_CODE_MAP.items():
            conn.execute(
                f"UPDATE {table} SET admission_type = ? WHERE admission_type = ?",
                (new, old),
            )


def backfill_normalized_city(force: bool = False) -> int:
    """Compute normalized_city from the raw city for rows missing it (or all,
    if force=True). Runs in Python because normalization is rule-based."""
    from .locations import normalize  # local import avoids a cycle at import time
    updated = 0
    with db() as conn:
        where = "" if force else "WHERE normalized_city IS NULL OR normalized_city = ''"
        rows = conn.execute(f"SELECT id, city FROM institutes {where}").fetchall()
        for r in rows:
            norm = normalize(r["city"])
            conn.execute("UPDATE institutes SET normalized_city = ? WHERE id = ?",
                         (norm, r["id"]))
            updated += 1
    return updated


# ---------------------------------------------------------------------------
# Upsert helpers
# ---------------------------------------------------------------------------
def upsert_institute(conn, college_code, college_name, city=None, district=None,
                     college_type=None, autonomous=0, naac_grade=None,
                     normalized_city=None) -> int:
    row = conn.execute("SELECT id FROM institutes WHERE college_code = ?", (college_code,)).fetchone()
    if row:
        conn.execute(
            """UPDATE institutes SET college_name=COALESCE(?,college_name),
               city=COALESCE(?,city), normalized_city=COALESCE(?,normalized_city),
               district=COALESCE(?,district), college_type=COALESCE(?,college_type),
               autonomous=COALESCE(?,autonomous), naac_grade=COALESCE(?,naac_grade)
               WHERE id=?""",
            (college_name, city, normalized_city, district, college_type,
             autonomous, naac_grade, row["id"]),
        )
        return row["id"]
    cur = conn.execute(
        """INSERT INTO institutes (college_code, college_name, city, normalized_city,
           district, college_type, autonomous, naac_grade) VALUES (?,?,?,?,?,?,?,?)""",
        (college_code, college_name, city, normalized_city, district,
         college_type, autonomous, naac_grade),
    )
    return cur.lastrowid


def upsert_branch(conn, branch_name, branch_code=None, degree="B.Tech") -> int:
    row = conn.execute("SELECT id FROM branches WHERE branch_name = ?", (branch_name,)).fetchone()
    if row:
        if branch_code:
            conn.execute("UPDATE branches SET branch_code=? WHERE id=?", (branch_code, row["id"]))
        return row["id"]
    cur = conn.execute(
        "INSERT INTO branches (branch_code, branch_name, degree) VALUES (?,?,?)",
        (branch_code, branch_name, degree),
    )
    return cur.lastrowid


def upsert_cutoff(conn, academic_year, admission_type, round_, college_id, branch_id,
                  category, gender, hu_ohu, cutoff_percentile) -> str:
    """Returns 'added', 'updated' or 'skipped'. Keeps the latest (newer) value."""
    row = conn.execute(
        """SELECT id, cutoff_percentile FROM cutoffs
           WHERE academic_year=? AND admission_type=? AND round=? AND college_id=?
             AND branch_id=? AND category=? AND gender=? AND hu_ohu=?""",
        (academic_year, admission_type, round_, college_id, branch_id, category, gender, hu_ohu),
    ).fetchone()
    if row:
        if abs(row["cutoff_percentile"] - cutoff_percentile) < 1e-9:
            return "skipped"
        conn.execute("UPDATE cutoffs SET cutoff_percentile=? WHERE id=?",
                     (cutoff_percentile, row["id"]))
        return "updated"
    conn.execute(
        """INSERT INTO cutoffs (academic_year, admission_type, round, college_id, branch_id,
           category, gender, hu_ohu, cutoff_percentile) VALUES (?,?,?,?,?,?,?,?,?)""",
        (academic_year, admission_type, round_, college_id, branch_id, category, gender, hu_ohu, cutoff_percentile),
    )
    return "added"


def batch_insert_cutoffs(conn, rows: List[Tuple]) -> int:
    """Fast path for large ingests. rows = (year, adm_type, round, college_id,
    branch_id, category, gender, hu_ohu, cutoff). Conflicts are ignored here;
    callers needing add/update/skip counts use upsert_cutoff instead."""
    conn.executemany(
        """INSERT OR IGNORE INTO cutoffs (academic_year, admission_type, round, college_id,
           branch_id, category, gender, hu_ohu, cutoff_percentile) VALUES (?,?,?,?,?,?,?,?,?)""",
        rows,
    )
    return len(rows)

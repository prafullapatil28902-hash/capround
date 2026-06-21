"""
Phase 1 — dataset isolation tests.

Asserts the CRITICAL rule: each admission type uses ONLY its own dataset, and no
read can run without a valid admission_type. Runs against the live cap.db
(read-only). Plain-stdlib runner so it works without pytest:

    py -m tests.test_isolation        (from backend/)
"""
from __future__ import annotations

import sys

from app.admission_types import (ADMISSION_TYPES, LEGACY_CODE_MAP, normalize_code,
                                  require_code)
from app.data_access import distinct_rounds, fetch_cutoff_rows, latest_year
from app.database import db, init_db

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


def test_require_code_rejects_invalid():
    for bad in (None, "", "  ", "NOPE", "ENGINEERING"):
        try:
            require_code(bad)
            check(f"require_code rejects {bad!r}", False, "did not raise")
        except ValueError:
            check(f"require_code rejects {bad!r}", True)


def test_legacy_codes_normalize():
    check("legacy FE -> FE_ENGINEERING", normalize_code("FE") == "FE_ENGINEERING")
    check("legacy DSE -> DSE_ENGINEERING", normalize_code("DSE") == "DSE_ENGINEERING")
    check("legacy PHARM -> FE_PHARMACY", normalize_code("PHARM") == "FE_PHARMACY")
    check("label resolves", normalize_code("First Year Engineering") == "FE_ENGINEERING")


def test_no_legacy_codes_in_db():
    with db() as conn:
        for table in ("cutoffs", "seat_matrix"):
            cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
            if "admission_type" not in cols:
                continue
            bad = conn.execute(
                f"SELECT COUNT(*) c FROM {table} WHERE admission_type IN ({','.join('?'*len(LEGACY_CODE_MAP))})",
                tuple(LEGACY_CODE_MAP.keys()),
            ).fetchone()["c"]
            check(f"{table} has no legacy codes after migration", bad == 0, f"{bad} legacy rows")


def test_fetch_is_isolated():
    """For every admission type present, fetched rows belong ONLY to that type."""
    with db() as conn:
        present = [r[0] for r in conn.execute(
            "SELECT DISTINCT admission_type FROM cutoffs").fetchall()]
        if not present:
            check("data present to test isolation", False, "cutoffs table empty — seed/ingest first")
            return
        for atype in present:
            year = latest_year(conn, atype)
            cats = [r[0] for r in conn.execute(
                "SELECT DISTINCT category FROM cutoffs WHERE admission_type=? LIMIT 3", (atype,))]
            leaked = 0
            total = 0
            for cat in cats:
                rows = fetch_cutoff_rows(conn, atype, year, cat)
                total += len(rows)
                leaked += sum(1 for r in rows if r["admission_type"] != atype)
            check(f"{atype}: fetched {total} rows, 0 from other types", leaked == 0,
                  f"{leaked} leaked")
            check(f"{atype}: rounds detected dynamically", len(distinct_rounds(conn, atype)) >= 1)


def test_fetch_requires_type():
    with db() as conn:
        try:
            fetch_cutoff_rows(conn, None, "2025", "OPEN")
            check("fetch_cutoff_rows rejects missing type", False, "did not raise")
        except ValueError:
            check("fetch_cutoff_rows rejects missing type", True)


def main():
    init_db()  # ensures migration ran
    print("Phase 1 isolation tests")
    test_require_code_rejects_invalid()
    test_legacy_codes_normalize()
    test_no_legacy_codes_in_db()
    test_fetch_requires_type()
    test_fetch_is_isolated()
    print(f"\n{_passed} passed, {_failed} failed")
    sys.exit(1 if _failed else 0)


if __name__ == "__main__":
    main()

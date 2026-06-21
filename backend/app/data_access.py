"""
Data-access layer — the ONE place cutoff data is read.

★ Dataset isolation rule ★
Every read takes ``admission_type`` as a REQUIRED argument and routes it through
``require_code`` (which raises on missing/unknown). Therefore no code path can
ever read another admission type's cutoffs, and there is no fallback to another
dataset. The engine and reports call these functions instead of writing SQL.
"""
from __future__ import annotations

from typing import List

from .admission_types import require_code

# Columns selected for prediction (kept identical to the previous engine query
# so behaviour is preserved).
_CUTOFF_SELECT = """
    SELECT c.round, c.category, c.sub_category, c.gender, c.hu_ohu, c.cutoff_percentile,
           c.cutoff_rank, c.admission_type,
           i.id AS college_id, i.college_code, i.college_name,
           i.city AS raw_city, i.normalized_city,
           i.college_type, i.autonomous, i.naac_grade,
           b.id AS branch_id, b.branch_name, b.degree
    FROM cutoffs c
    JOIN institutes i ON i.id = c.college_id
    JOIN branches  b ON b.id = c.branch_id
"""


def latest_year(conn, admission_type: str) -> str | None:
    code = require_code(admission_type)
    row = conn.execute(
        "SELECT MAX(academic_year) AS y FROM cutoffs WHERE admission_type = ?",
        (code,),
    ).fetchone()
    return row["y"] if row and row["y"] else None


def fetch_cutoff_rows(conn, admission_type: str, academic_year: str,
                      category: str) -> List[dict]:
    """All cutoff rows for ONE admission type / year / category."""
    code = require_code(admission_type)
    q = _CUTOFF_SELECT + " WHERE c.admission_type = ? AND c.academic_year = ? AND c.category = ?"
    return [dict(r) for r in conn.execute(q, (code, academic_year, category)).fetchall()]


def distinct_rounds(conn, admission_type: str, academic_year: str | None = None) -> List[str]:
    """Dynamically detected CAP rounds for a type (no hardcoded counts)."""
    code = require_code(admission_type)
    if academic_year:
        rows = conn.execute(
            "SELECT DISTINCT round FROM cutoffs WHERE admission_type = ? AND academic_year = ? ORDER BY round",
            (code, academic_year),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT DISTINCT round FROM cutoffs WHERE admission_type = ? ORDER BY round",
            (code,),
        ).fetchall()
    return [r[0] for r in rows]


def college_round_history(conn, admission_type: str, academic_year: str,
                          college_id: int, branch_id: int, category: str,
                          hu_ohu: str | None = None) -> dict:
    """Round -> cutoff history for one college+branch+category (this type only)."""
    code = require_code(admission_type)
    params = [code, academic_year, college_id, branch_id, category]
    extra = ""
    if hu_ohu:
        extra = " AND hu_ohu = ?"
        params.append(hu_ohu)
    rows = conn.execute(
        "SELECT round, cutoff_percentile FROM cutoffs "
        "WHERE admission_type=? AND academic_year=? AND college_id=? AND branch_id=? "
        "AND category=?" + extra + " ORDER BY round",
        params,
    ).fetchall()
    return {r["round"]: r["cutoff_percentile"] for r in rows}

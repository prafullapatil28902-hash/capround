"""
FE Engineering ingestion (Phase: FE ingestion).

Inserts parsed FE rows into `cutoffs` strictly under admission_type =
'FE_ENGINEERING'. Properties guaranteed:

  * ATOMIC — the whole run is one transaction (commit on success, rollback on any
    error). DSE_ENGINEERING rows are never read or written.
  * ISOLATED — admission_type is hard-coded to FE_ENGINEERING on every insert.
  * DEDUPLICATED — an application-level key (incl. sub_category + quota) is used;
    duplicates within the batch and against already-stored FE rows are skipped.
  * REPORTED — returns inserted / skipped(dup) / skipped(invalid) / duplicates.
"""
from __future__ import annotations

import json
from typing import List, Tuple

from .admission_types import require_code
from .database import db, init_db, upsert_branch, upsert_institute
from .fe_parser import parse_fe_pdf
from .locations import normalize as normalize_location

FE = "FE_ENGINEERING"


def _key(r: dict) -> tuple:
    """Dedup key — mirrors the widened UNIQUE constraint (None -> ''). Includes
    raw_seat_code so two distinct seat codes can never collide."""
    return (
        r.get("academic_year") or "", FE, r.get("cap_round") or "",
        r["_college_id"], r["_branch_id"], r.get("branch_code") or "", r["category"],
        r.get("sub_category") or "", r.get("quota") or "",
        r.get("gender") or "All", r.get("hu_ohu") or "",
        r.get("raw_seat_code") or "",
    )


def ingest_fe_files(paths: List[str], default_year="2025") -> dict:
    require_code(FE)  # sanity: the target type exists
    init_db()         # ensure schema + widened UNIQUE are in place

    file_reports = []
    inserted = skipped_dup = skipped_invalid = 0
    parsed_total = 0

    with db() as conn:  # ★ single ingestion transaction
        # preload existing FE keys so re-runs are idempotent (and DSE is never touched)
        seen = set()
        for row in conn.execute(
            "SELECT academic_year, round, college_id, branch_id, branch_code, category, "
            "sub_category, quota, gender, hu_ohu, raw_seat_code FROM cutoffs WHERE admission_type=?",
            (FE,),
        ):
            seen.add((row[0] or "", FE, row[1] or "", row[2], row[3], row[4] or "", row[5],
                      row[6] or "", row[7] or "", row[8] or "All", row[9] or "", row[10] or ""))

        ccache: dict = {}
        bcache: dict = {}

        for path in paths:
            res = parse_fe_pdf(path)
            rows = res["rows"]
            parsed_total += len(rows)
            f_ins = f_dup = f_inv = 0

            cur = conn.execute(
                "INSERT INTO ingestion_files (filename, admission_type, academic_year, "
                "detected_rounds, status) VALUES (?,?,?,?,?)",
                (path.replace("\\", "/").split("/")[-1], FE, res.get("year") or default_year,
                 json.dumps(sorted({r["cap_round"] for r in rows if r["cap_round"]})), "running"),
            )
            file_id = cur.lastrowid

            for r in rows:
                if not r.get("college_code") or not r.get("branch") or r.get("cutoff_value") is None:
                    f_inv += 1; continue
                ck = r["college_code"]
                cid = ccache.get(ck)
                if cid is None:
                    cid = upsert_institute(conn, ck, r["college_name"], None, None,
                                           r.get("college_type"), 0,
                                           normalized_city=normalize_location(r.get("region")))
                    ccache[ck] = cid
                bn = r["branch"]
                bid = bcache.get(bn)
                if bid is None:
                    bid = upsert_branch(conn, bn, r.get("branch_code"))
                    bcache[bn] = bid
                r["_college_id"] = cid; r["_branch_id"] = bid
                k = _key(r)
                if k in seen:
                    f_dup += 1; continue
                seen.add(k)
                conn.execute(
                    "INSERT INTO cutoffs (academic_year, admission_type, round, college_id, "
                    "branch_id, branch_code, category, sub_category, quota, gender, home_university, region, "
                    "hu_ohu, cutoff_percentile, cutoff_rank, raw_seat_code, source_file_id, needs_review) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0)",
                    (r["academic_year"] or default_year, FE, r["cap_round"], cid, bid,
                     r.get("branch_code"), r["category"], r.get("sub_category"), r.get("quota"),
                     r.get("gender") or "All", r.get("home_university"), r.get("region"), r.get("hu_ohu"),
                     r["cutoff_value"], r.get("cutoff_rank"), r.get("raw_seat_code"), file_id),
                )
                f_ins += 1

            conn.execute(
                "UPDATE ingestion_files SET status='done', rows_added=?, rows_skipped=?, rows_flagged=? "
                "WHERE id=?", (f_ins, f_dup + f_inv, f_inv, file_id))
            inserted += f_ins; skipped_dup += f_dup; skipped_invalid += f_inv
            file_reports.append({"file": path.split("/")[-1].split("\\")[-1],
                                 "parsed": len(rows), "inserted": f_ins,
                                 "duplicates": f_dup, "invalid": f_inv,
                                 "rounds": sorted({r["cap_round"] for r in rows if r["cap_round"]})})

        dist = dict(conn.execute(
            "SELECT admission_type, COUNT(*) FROM cutoffs GROUP BY admission_type").fetchall())

    return {
        "parsed_total": parsed_total,
        "inserted": inserted,
        "skipped_total": skipped_dup + skipped_invalid,
        "duplicates_detected": skipped_dup,
        "skipped_invalid": skipped_invalid,
        "admission_type_distribution": dist,
        "files": file_reports,
    }

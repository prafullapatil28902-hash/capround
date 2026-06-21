"""
FE Engineering parser — extraction PREVIEW (no database writes).

Usage:  py preview_fe.py "C:\\path\\to\\CAP 1 FE.pdf"

Prints: total rows, sample 50 rows, parsing warnings, ambiguous count,
missing-value counts. Inserts NOTHING into the database.
"""
import sys
from collections import Counter

from app.fe_parser import parse_fe_pdf

REQUIRED = ["academic_year", "cap_round", "college_code", "college_name",
            "branch", "category", "cutoff_value"]
OPTIONAL = ["sub_category", "quota", "home_university", "region", "cutoff_rank"]


def main(path):
    res = parse_fe_pdf(path, log=lambda m: print("LOG:", m))
    rows = res["rows"]
    print("\n" + "=" * 70)
    print(f"FILE: {path}")
    print(f"Pages: {res['pages']}  |  Detected Year: {res['year']}  |  Round: {res['round']}")
    print("=" * 70)

    print(f"\nTOTAL ROWS EXTRACTED: {len(rows)}")
    print(f"AMBIGUOUS ROWS (undecodable seat code / missing context): {res.get('ambiguous', 0)}")
    print(f"VACANT SEATS (code present, no cutoff this round — not extracted): {res.get('vacant', 0)}")

    # missing-value counts
    print("\nMISSING-VALUE COUNTS (per field):")
    for f in REQUIRED + OPTIONAL:
        miss = sum(1 for r in rows if r.get(f) in (None, "", []))
        tag = "REQUIRED" if f in REQUIRED else "optional"
        print(f"  {f:18} missing in {miss:>6} / {len(rows)} rows   [{tag}]")

    # distributions (sanity)
    print("\nDISTINCT VALUES (sanity):")
    print("  colleges:", len({r['college_code'] for r in rows}),
          "| branches:", len({r['branch'] for r in rows}),
          "| rounds:", sorted({r['cap_round'] for r in rows}),
          "| years:", sorted({r['academic_year'] for r in rows}))
    print("  categories:", dict(Counter(r['category'] for r in rows)))
    print("  hu_ohu:", dict(Counter(r['hu_ohu'] for r in rows)))
    print("  quota:", dict(Counter(r['quota'] for r in rows)))
    print("  sub_category:", dict(Counter(r['sub_category'] for r in rows if r['sub_category'])))

    # warnings
    w = res["warnings"]
    print(f"\nPARSING WARNINGS: {len(w)}")
    for line in w[:20]:
        print("  -", line)
    if len(w) > 20:
        print(f"  ... and {len(w) - 20} more")

    # sample 50
    print("\nSAMPLE 50 ROWS:")
    hdr = ["code", "branch", "cat", "sub", "G", "hu", "quota", "pct", "rank", "HU-univ"]
    print("  " + " | ".join(h.ljust(w2) for h, w2 in zip(hdr, [6, 20, 6, 6, 6, 4, 14, 10, 8, 18])))
    for r in rows[:50]:
        cells = [r["college_code"], (r["branch"] or "")[:20], r["category"],
                 (r["sub_category"] or "-"), r["gender"][:4], (r["hu_ohu"] or "-"),
                 (r["quota"] or "-")[:14], str(r["cutoff_value"]), str(r["cutoff_rank"]),
                 (r["home_university"] or "-")[:18]]
        widths = [6, 20, 6, 6, 6, 4, 14, 10, 8, 18]
        print("  " + " | ".join(str(c).ljust(w2) for c, w2 in zip(cells, widths)))

    print("\n>>> PREVIEW ONLY — nothing was written to the database. <<<")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print('Usage: py preview_fe.py "<path to FE PDF>"'); sys.exit(1)
    main(sys.argv[1])

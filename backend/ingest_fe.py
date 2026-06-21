"""Run FE Engineering ingestion on the 3 CAP PDFs + prove DSE is untouched."""
import sqlite3

from app.fe_ingest import ingest_fe_files

FE_PDFS = [
    "C:/Users/hp/Downloads/CAP 1 FE.pdf",
    "C:/Users/hp/Downloads/cap 2 fe.pdf",
    "C:/Users/hp/Downloads/cap 3 fe.pdf",
]


def dse_fingerprint():
    c = sqlite3.connect("cap.db")
    n, s, mn, mx = c.execute(
        "SELECT COUNT(*), COALESCE(ROUND(SUM(cutoff_percentile),4),0), "
        "COALESCE(MIN(cutoff_percentile),0), COALESCE(MAX(cutoff_percentile),0) "
        "FROM cutoffs WHERE admission_type='DSE_ENGINEERING'").fetchone()
    c.close()
    return {"rows": n, "sum_pct": s, "min": mn, "max": mx}


before = dse_fingerprint()
print("DSE fingerprint BEFORE:", before)

report = ingest_fe_files(FE_PDFS)

print("\n================ FE INGESTION REPORT ================")
print("Total FE rows parsed   :", report["parsed_total"])
print("Total FE rows inserted :", report["inserted"])
print("Rows skipped (total)   :", report["skipped_total"])
print("  - duplicates detected:", report["duplicates_detected"])
print("  - invalid/missing    :", report["skipped_invalid"])
print("\nPer-file:")
for f in report["files"]:
    print(f"  {f['file']:16} parsed={f['parsed']:6} inserted={f['inserted']:6} "
          f"dup={f['duplicates']:5} invalid={f['invalid']:4} rounds={f['rounds']}")

print("\nFINAL admission_type distribution:")
for k, v in sorted(report["admission_type_distribution"].items()):
    print(f"  {k:18} {v}")

after = dse_fingerprint()
print("\nDSE fingerprint AFTER :", after)
print("DSE UNTOUCHED:", before == after)

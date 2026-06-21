"""
FE Engineering REPAIR + clean re-ingestion.

Steps:
 1. Snapshot DSE fingerprint + old FE count.
 2. Apply the latest schema (UNIQUE now includes raw_seat_code).
 3. Rebuild FE from scratch: delete all FE_ENGINEERING cutoffs + FE ingestion_files.
 4. Re-ingest the 3 FE PDFs with the repaired parser.
 5. Verify: counts, recovered, duplicates, integrity, DSE untouched, and the
    previously-affected colleges/branches.
"""
import sqlite3

from app.database import db, init_db
from app.fe_ingest import ingest_fe_files

FE_PDFS = [
    "C:/Users/hp/Downloads/CAP 1 FE.pdf",
    "C:/Users/hp/Downloads/cap 2 fe.pdf",
    "C:/Users/hp/Downloads/cap 3 fe.pdf",
]


def dse_fp():
    c = sqlite3.connect("cap.db")
    r = c.execute("SELECT COUNT(*), COALESCE(ROUND(SUM(cutoff_percentile),4),0), "
                  "COALESCE(MIN(cutoff_percentile),0), COALESCE(MAX(cutoff_percentile),0) "
                  "FROM cutoffs WHERE admission_type='DSE_ENGINEERING'").fetchone()
    c.close()
    return {"rows": r[0], "sum": r[1], "min": r[2], "max": r[3]}


# 1. snapshot
dse_before = dse_fp()
init_db()  # 2. apply migration (adds raw_seat_code to UNIQUE; copies DSE+old FE verbatim)
with db() as conn:
    old_fe = conn.execute("SELECT COUNT(*) FROM cutoffs WHERE admission_type='FE_ENGINEERING'").fetchone()[0]
    # 3. rebuild FE from scratch
    conn.execute("DELETE FROM cutoffs WHERE admission_type='FE_ENGINEERING'")
    conn.execute("DELETE FROM ingestion_files WHERE admission_type='FE_ENGINEERING'")

# 4. re-ingest
report = ingest_fe_files(FE_PDFS)
new_fe = report["admission_type_distribution"].get("FE_ENGINEERING", 0)
dse_after = dse_fp()

ORIGINAL_FE = 84141  # pre-repair buggy ingestion (prior phase baseline)
print("\n==================== FE REPAIR REPORT ====================")
print(f"Old FE row count (pre-repair baseline) : {ORIGINAL_FE}")
print(f"DB FE count just before this rebuild    : {old_fe}  (intermediate)")
print(f"New FE row count                        : {new_fe}")
print(f"Recovered records (vs pre-repair)       : {new_fe - ORIGINAL_FE}")
print(f"FE rows parsed                          : {report['parsed_total']}")
print(f"Remaining duplicates                    : {report['duplicates_detected']}")
print(f"Invalid/skipped                         : {report['skipped_invalid']}")
print("\nFinal admission_type distribution:")
for k, v in sorted(report["admission_type_distribution"].items()):
    print(f"  {k:18} {v}")

print("\n-------- DATA INTEGRITY --------")
with db() as conn:
    print(" integrity_check   :", conn.execute("PRAGMA integrity_check").fetchone()[0])
    print(" foreign_key_check :", conn.execute("PRAGMA foreign_key_check").fetchall() or "OK (none)")
print(f" DSE before        : {dse_before}")
print(f" DSE after         : {dse_after}")
print(f" DSE UNTOUCHED     : {dse_before == dse_after}")

print("\n-------- EXAMPLE VERIFICATION: R-variant seats kept distinct (01002) --------")
with db() as conn:
    q = """SELECT b.branch_name, c.category, c.sub_category, c.raw_seat_code, c.cutoff_percentile
           FROM cutoffs c JOIN institutes i ON i.id=c.college_id JOIN branches b ON b.id=c.branch_id
           WHERE c.admission_type='FE_ENGINEERING' AND i.college_code='01002' AND c.round='1'
             AND c.raw_seat_code IN ('DEFOBCS','DEFROBCS','PWDOBCS','PWDROBCS')
           ORDER BY b.branch_name, c.raw_seat_code"""
    for r in conn.execute(q):
        print(f"  {r[0][:30]:30} {r[1]:5} {str(r[2]):10} {r[3]:10} pct={r[4]}")

print("\n-------- EXAMPLE VERIFICATION: branch carry-over fixed (03025 SVKM, letter-suffixed codes) --------")
with db() as conn:
    q = """SELECT b.branch_name, c.raw_seat_code, c.cutoff_percentile
           FROM cutoffs c JOIN institutes i ON i.id=c.college_id JOIN branches b ON b.id=c.branch_id
           WHERE c.admission_type='FE_ENGINEERING' AND i.college_code='03025' AND c.round='1'
             AND c.raw_seat_code='GOPENH' ORDER BY b.branch_name"""
    rows = conn.execute(q).fetchall()
    for r in rows:
        print(f"  {r[0][:45]:45} GOPENH pct={r[2]}")
    mech = [r for r in rows if 'Mechanical' in r[0]]
    print(f"  -> distinct branches with GOPENH: {len(rows)} | any wrongly 'Mechanical'? {len(mech)>0}")

print("\n-------- EXAMPLE VERIFICATION: same branch name, distinct programs preserved (03033 K/L variants) --------")
with db() as conn:
    q = """SELECT b.branch_name, c.branch_code, c.raw_seat_code, c.cutoff_percentile
           FROM cutoffs c JOIN institutes i ON i.id=c.college_id JOIN branches b ON b.id=c.branch_id
           WHERE c.admission_type='FE_ENGINEERING' AND i.college_code='03033' AND c.round='1'
             AND b.branch_name='Computer Engineering' AND c.raw_seat_code='GOPENS'
           ORDER BY c.branch_code"""
    for r in conn.execute(q):
        print(f"  {r[0][:22]:22} program={r[1]:14} GOPENS pct={r[3]}")

print("\n-------- AUTOMATED CHECKS --------")
with db() as conn:
    # exact-duplicate cutoff rows on the FULL identity (should be 0 — UNIQUE enforces it)
    dup = conn.execute("""
        SELECT COUNT(*) FROM (
          SELECT academic_year,round,college_id,branch_id,COALESCE(branch_code,''),category,
                 COALESCE(sub_category,''),COALESCE(quota,''),gender,hu_ohu,COALESCE(raw_seat_code,''),
                 COUNT(*) n FROM cutoffs WHERE admission_type='FE_ENGINEERING'
          GROUP BY 1,2,3,4,5,6,7,8,9,10,11 HAVING n>1)""").fetchone()[0]
    print(f" exact duplicate cutoff rows remaining in DB: {dup}")
    # any TWO rows with the same full identity but DIFFERENT cutoff value (data loss risk)
    conflict = conn.execute("""
        SELECT COUNT(*) FROM (
          SELECT academic_year,round,college_id,branch_id,COALESCE(branch_code,''),category,
                 COALESCE(sub_category,''),COALESCE(quota,''),gender,hu_ohu,COALESCE(raw_seat_code,''),
                 COUNT(DISTINCT cutoff_percentile) d FROM cutoffs WHERE admission_type='FE_ENGINEERING'
          GROUP BY 1,2,3,4,5,6,7,8,9,10,11 HAVING d>1)""").fetchone()[0]
    print(f" identity groups with conflicting cutoff values (must be 0): {conflict}")

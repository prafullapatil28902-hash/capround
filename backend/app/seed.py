"""
Seed the database with a realistic Maharashtra CAP sample dataset so the app is
fully functional out of the box (no upload required to explore it).

Run:  py -m app.seed        (from the backend/ directory)
"""
from __future__ import annotations

import random

from .database import (db, init_db, upsert_branch, upsert_cutoff,
                       upsert_institute)
from .locations import normalize as normalize_location

YEAR = "2024"
ROUNDS = ["1", "2", "3"]
CATEGORIES = ["OPEN", "OBC", "EWS", "SC", "ST", "VJ", "NT-B", "SBC"]

# (code, name, city, district, type, autonomous, naac, base_open_cutoff_for_CSE)
COLLEGES = [
    ("EN1001", "College of Engineering Pune (COEP)", "Pune", "Pune", "Government", 1, "A++", 99.4),
    ("EN1002", "Veermata Jijabai Technological Institute (VJTI)", "Mumbai", "Mumbai", "Government", 1, "A++", 99.5),
    ("EN1003", "Sardar Patel Institute of Technology", "Mumbai", "Mumbai", "Autonomous", 1, "A+", 99.1),
    ("EN1004", "Pune Institute of Computer Technology (PICT)", "Pune", "Pune", "Private", 1, "A+", 99.2),
    ("EN1005", "Vishwakarma Institute of Technology (VIT)", "Pune", "Pune", "Autonomous", 1, "A+", 98.6),
    ("EN1006", "Pimpri Chinchwad College of Engineering (PCCOE)", "Pune", "Pune", "Autonomous", 1, "A", 97.8),
    ("EN1007", "Dwarkadas J. Sanghvi College of Engineering", "Mumbai", "Mumbai", "Autonomous", 1, "A", 98.0),
    ("EN1008", "K. J. Somaiya College of Engineering", "Mumbai", "Mumbai", "Autonomous", 1, "A", 97.5),
    ("EN1009", "Cummins College of Engineering for Women", "Pune", "Pune", "Government Aided", 1, "A", 96.9),
    ("EN1010", "MIT World Peace University", "Pune", "Pune", "Private", 1, "A+", 96.4),
    ("EN1011", "Walchand College of Engineering", "Sangli", "Sangli", "Government Aided", 1, "A", 96.0),
    ("EN1012", "Government College of Engineering, Nagpur", "Nagpur", "Nagpur", "Government", 0, "A", 95.2),
    ("EN1013", "Government College of Engineering, Aurangabad", "Aurangabad", "Aurangabad", "Government", 1, "A", 94.8),
    ("EN1014", "Sinhgad College of Engineering", "Pune", "Pune", "Private", 0, "B++", 92.5),
    ("EN1015", "Ramrao Adik Institute of Technology", "Navi Mumbai", "Thane", "Autonomous", 1, "A", 93.4),
    ("EN1016", "Thadomal Shahani Engineering College", "Mumbai", "Mumbai", "Autonomous", 1, "A", 95.1),
    ("EN1017", "Vidyalankar Institute of Technology", "Mumbai", "Mumbai", "Private", 0, "A", 92.0),
    ("EN1018", "G. H. Raisoni College of Engineering", "Nagpur", "Nagpur", "Autonomous", 1, "A", 89.5),
    ("EN1019", "Government College of Engineering, Karad", "Karad", "Satara", "Government", 0, "A", 93.0),
    ("EN1020", "D. Y. Patil College of Engineering, Akurdi", "Pune", "Pune", "Private", 0, "B++", 90.0),
]

# (branch_name, code, degree, relative offset from college's base CSE cutoff)
BRANCHES = [
    ("Computer Engineering", "CE", "B.Tech", 0.0),
    ("Computer Science and Engineering", "CSE", "B.Tech", -0.2),
    ("Information Technology", "IT", "B.Tech", -1.0),
    ("Artificial Intelligence and Data Science", "AIDS", "B.Tech", -0.6),
    ("Artificial Intelligence and Machine Learning", "AIML", "B.Tech", -0.8),
    ("Electronics and Telecommunication", "ENTC", "B.Tech", -3.0),
    ("Electrical Engineering", "EE", "B.Tech", -5.0),
    ("Mechanical Engineering", "ME", "B.Tech", -6.0),
    ("Civil Engineering", "CIV", "B.Tech", -9.0),
    ("Chemical Engineering", "CHE", "B.Tech", -7.5),
]

# category relaxation from OPEN cutoff (approximate, percentile points)
CATEGORY_DROP = {"OPEN": 0, "EWS": 1.5, "OBC": 2.5, "SBC": 4, "VJ": 5,
                 "NT-B": 6, "SC": 9, "ST": 13}

HU_BUCKETS = ["HU", "OHU", "SL"]


def seed():
    init_db()
    random.seed(42)
    with db() as conn:
        # wipe existing sample data for idempotency
        conn.execute("DELETE FROM cutoffs")
        conn.execute("DELETE FROM seat_matrix")
        conn.execute("DELETE FROM branches")
        conn.execute("DELETE FROM institutes")

        branch_ids = {}
        for name, code, degree, _ in BRANCHES:
            branch_ids[name] = upsert_branch(conn, name, code, degree)

        # Per admission type, the base CSE cutoff differs in scale:
        #   FE  -> CET percentile (from the COLLEGES table)
        #   DSE -> diploma aggregate %, typically a few points lower & flatter
        ADMISSION_BASES = {"FE_ENGINEERING": 0.0, "DSE_ENGINEERING": -4.0}

        n_cut = 0
        for code, name, city, district, ctype, auto, naac, base in COLLEGES:
            cid = upsert_institute(conn, code, name, city, district, ctype, auto, naac,
                                   normalized_city=normalize_location(city))
            for bname, bcode, degree, boff in BRANCHES:
                for adm, adm_off in ADMISSION_BASES.items():
                    open_base = base + boff + adm_off
                    conn.execute(
                        "INSERT OR IGNORE INTO seat_matrix (academic_year, admission_type, college_id, branch_id, seat_type, seats) VALUES (?,?,?,?,?,?)",
                        (YEAR, adm, cid, branch_ids[bname], "OPEN", random.choice([6, 12, 18] if adm == "DSE_ENGINEERING" else [30, 60, 120])),
                    )
                    for cat, drop in CATEGORY_DROP.items():
                        cat_open = open_base - drop
                        for hu in HU_BUCKETS:
                            hu_adj = {"HU": 0.0, "OHU": 0.4, "SL": 0.2}[hu]
                            r1 = cat_open + hu_adj
                            for rnd in ROUNDS:
                                drift = {"1": 0.0, "2": -0.6, "3": -1.1}[rnd]
                                noise = random.uniform(-0.25, 0.25)
                                val = max(40.0, min(99.95, r1 + drift + noise))
                                upsert_cutoff(conn, YEAR, adm, rnd, cid, branch_ids[bname],
                                              cat, "All", hu, round(val, 3))
                                n_cut += 1
        print(f"Seeded {len(COLLEGES)} colleges, {len(BRANCHES)} branches, {n_cut} cutoff rows (FE + DSE).")


if __name__ == "__main__":
    seed()

"""
Parser for Maharashtra DTE / CET-Cell FIRST YEAR ENGINEERING CAP cutoff PDFs.

Separate from the DSE parser (app/dte_parser.py untouched). FE format:

  01012 - Government College of Engineering,Yavatmal      <- college_code - name
  0101261210 - Mechanical Engineering                     <- choice_code - branch
  Status:
  Government  Home University : Sant Gadge Baba ...        <- type + home university
  Home University Seats Allotted to Home University Candidates   <- QUOTA group header
  GOPENH GSCH ... PWDROBCS DEFROBCS TFWS ORPHAN EWS       <- seat codes
  I                                                        <- stage (roman)
  82911 (73.74) 128342 (54.58) ...                        <- RANK (percentile%) pairs
  Stage                                                    <- ends the group

Seat-code legend: start G=General / L=Ladies; end H=Home, O=Other, S=State,
AI=All India. Reserved special seats: PWD / DEF(ence) / ORPHAN / TFWS, sometimes
with an 'R' (reserved) infix, e.g. PWDROBCS = PWD-reserved OBC State.

NOTE: PyMuPDF wraps long code lines (e.g. 'PWDROBCS' -> 'PWDROBC' + 'S'); the
group collector repairs these fragments.

★ PREVIEW ONLY — this module performs NO database writes.
"""
from __future__ import annotations

import re
from typing import Callable, List

try:
    import fitz  # PyMuPDF (module-load import; see dte_parser note)
except ImportError:  # pragma: no cover
    fitz = None

COLLEGE_RE = re.compile(r"^(\d{4,6})\s*-\s*(.+)$")
# choice codes may carry a trailing letter (e.g. autonomous-university courses
# like '0302524270U'); capture the optional suffix so the branch is recognised.
BRANCH_RE = re.compile(r"^(\d{8,12}[A-Z]*)\s*-\s*(.+)$")
RANK_RE = re.compile(r"^\d{1,7}$")
PCT_RE = re.compile(r"^\((\d{1,3}(?:\.\d+)?)\)$")
ROMAN = {"I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"}
YEAR_RE = re.compile(r"Year\s+(20\d{2})")
YEAR_RANGE_RE = re.compile(r"(20\d{2})\s*-\s*\d{2,4}")   # e.g. "2025-26"
ROUND_RE = re.compile(r"CAP\s*Round\s*-?\s*(VI|IV|V|I{1,3}|\d)", re.IGNORECASE)
ROUND_MAP = {"I": "1", "II": "2", "III": "3", "IV": "4", "V": "5", "VI": "6"}

_SEAT_RE = re.compile(
    r"^(?P<g>[GL])?"
    r"(?P<sub>PWD|DEFENCE|DEF|ORPHAN|TFWS)?"
    r"(?P<r>R)?"          # 'Reserved' variant — a DISTINCT seat type, never collapsed
    r"(?P<cat>OPEN|SEBC|EWS|OBC|NT1|NT2|NT3|NTA|NTB|NTC|NTD|VJ|SC|ST|MI)"
    r"(?P<hu>H|O|S|AI)?$"
)
_STANDALONE = {"TFWS": "TFWS", "ORPHAN": "Orphan", "TFWO": "TFWS", "TFWH": "TFWS"}
# Minority-institute seat codes (Linguistic/Religious minority colleges).
_MINORITY = {"MI", "MH", "MIM", "MIH", "MIS"}
_CAT_MAP = {
    "OPEN": "OPEN", "SC": "SC", "ST": "ST", "OBC": "OBC", "SEBC": "SBC",
    "EWS": "EWS", "VJ": "VJ", "NT1": "NT-B", "NT2": "NT-C", "NT3": "NT-D",
    "NTA": "VJ", "NTB": "NT-B", "NTC": "NT-C", "NTD": "NT-D", "MI": "MINORITY",
}
_HU_MAP = {"H": "HU", "O": "OHU", "S": "SL", "AI": "AI"}
_SUB_MAP = {"PWD": "PWD", "DEF": "Defence", "DEFENCE": "Defence",
            "ORPHAN": "Orphan", "TFWS": "TFWS"}

# Coarse Home-University -> region (FE PDFs don't print region separately).
_HU_REGION = [
    ("savitribai phule pune", "Pune"), ("pune", "Pune"),
    ("mumbai", "Mumbai"), ("dr. babasaheb ambedkar techno", "Raigad"),
    ("shivaji", "Kolhapur"), ("amravati", "Amravati"), ("nagpur", "Nagpur"),
    ("gondwana", "Gadchiroli"), ("nanded", "Nanded"),
    ("dr. babasaheb ambedkar marathwada", "Aurangabad"),
    ("north maharashtra", "Jalgaon"), ("kavayitri bahinabai", "Jalgaon"),
    ("solapur", "Solapur"), ("sant gadge baba", "Amravati"),
]


def _region_from_hu(hu: str | None) -> str | None:
    if not hu:
        return None
    low = hu.lower()
    for key, region in _HU_REGION:
        if key in low:
            return region
    return None


def decode_seat(code: str):
    """Decode a seat code -> dict(category, sub_category, gender, hu_ohu) or None."""
    c = code.strip().upper()
    if c in _STANDALONE:
        return {"category": "OPEN", "sub_category": _STANDALONE[c],
                "gender": "All", "hu_ohu": None}
    if c in _MINORITY:
        return {"category": "MINORITY", "sub_category": "Minority",
                "gender": "All", "hu_ohu": None}
    m = _SEAT_RE.match(c)
    if not m:
        return None
    cat = _CAT_MAP.get(m.group("cat"))
    if not cat:
        return None
    # build sub_category, keeping the Reserved ('R') variant distinct
    sub = _SUB_MAP.get(m.group("sub")) if m.group("sub") else None
    if m.group("r"):
        sub = f"{sub}-R" if sub else "Reserved"
    return {
        "category": cat,
        "sub_category": sub,
        "gender": "Female" if m.group("g") == "L" else "All",
        "hu_ohu": _HU_MAP.get(m.group("hu")) if m.group("hu") else None,
    }


def _is_code_like(s: str) -> bool:
    return bool(re.fullmatch(r"[A-Z0-9]{2,15}", s)) and bool(re.search(r"[A-Z]{2,}", s))


def _quota_from_header(line: str) -> str | None:
    low = line.lower()
    if "state level" in low:
        return "State Level"
    if "all india" in low:
        return "All India"
    if "minority" in low:
        return "Minority"
    if "home university seats allotted to home university" in low:
        return "Home University"
    if "home university seats allotted to other than home" in low:
        return "Home University (to OTHU)"
    if "other than home university seats allotted to other than home" in low:
        return "Other Than Home University"
    if "other than home university seats allotted to home" in low:
        return "Other Than Home University (to HU)"
    if "seats allotted" in low:
        return line.strip()
    return None


def _is_boundary(line: str) -> bool:
    return bool(COLLEGE_RE.match(line) or BRANCH_RE.match(line)
                or _quota_from_header(line) or line.startswith("Status"))


def parse_fe_pdf(path_or_bytes, log: Callable[[str], None] | None = None,
                 page_progress: Callable[[float], None] | None = None) -> dict:
    log = log or (lambda m: None)
    warnings: List[str] = []
    if fitz is None:
        return {"rows": [], "warnings": ["PyMuPDF not installed"], "pages": 0,
                "year": None, "round": None, "ambiguous": 0, "vacant": 0}

    doc = (fitz.open(stream=path_or_bytes, filetype="pdf")
           if isinstance(path_or_bytes, (bytes, bytearray)) else fitz.open(path_or_bytes))
    pages = doc.page_count

    rows: List[dict] = []
    year = round_no = None
    college = branch = college_type = home_university = None
    ambiguous = vacant = 0

    for pidx in range(pages):
        text = doc[pidx].get_text()
        if year is None:
            ym = YEAR_RE.search(text) or YEAR_RANGE_RE.search(text)
            if ym:
                year = ym.group(1)
        if round_no is None:
            rm = ROUND_RE.search(text)
            if rm:
                g = rm.group(1).upper()
                round_no = ROUND_MAP.get(g, g if g.isdigit() else None)

        lines = [l.strip() for l in text.splitlines() if l.strip()]
        i, n = 0, len(lines)
        while i < n:
            ln = lines[i]

            if BRANCH_RE.match(ln):
                m = BRANCH_RE.match(ln)
                branch = (m.group(1), m.group(2).strip()); i += 1; continue
            if COLLEGE_RE.match(ln):
                m = COLLEGE_RE.match(ln)
                college = (m.group(1), m.group(2).strip())
                # reset branch + context so nothing carries over to a new college
                branch = college_type = home_university = None; i += 1; continue
            if ln.startswith("Status"):
                nxt = lines[i + 1] if i + 1 < n else ""
                if "Home University" in nxt and ":" in nxt:
                    left, right = nxt.split("Home University", 1)
                    college_type = left.strip() or None
                    home_university = right.split(":", 1)[1].strip() or None
                    i += 2
                else:
                    i += 1
                continue

            quota = _quota_from_header(ln)
            if quota:
                i += 1
                # ---- collect code group (repair wrapped fragments) ----
                codes: List[str] = []
                while i < n and lines[i] not in ROMAN and not _is_boundary(lines[i]) \
                        and lines[i] != "Stage":
                    frag = lines[i]
                    # repair a single-char wrapped suffix only (e.g. 'PWDROBC'+'S');
                    # 2-char tokens like 'MH' are real codes, not wrap fragments.
                    if codes and len(frag) == 1 and re.fullmatch(r"[A-Z]", frag):
                        codes[-1] += frag
                    elif _is_code_like(frag):
                        codes.append(frag)
                    else:
                        break
                    i += 1
                while i < n and lines[i] in ROMAN:   # skip stage marker
                    i += 1

                def _emit(code, rank, pct):
                    decoded = decode_seat(code)
                    if not decoded:
                        return "ambiguous"
                    if pct is None:
                        return "vacant"
                    if not college or not branch:
                        return "ambiguous"
                    rows.append({
                        "academic_year": year, "cap_round": round_no,
                        "college_code": college[0], "college_name": college[1],
                        "college_type": college_type,
                        "branch_code": branch[0], "branch": branch[1],
                        "category": decoded["category"],
                        "sub_category": decoded["sub_category"],
                        "quota": quota, "gender": decoded["gender"],
                        "home_university": home_university,
                        "region": _region_from_hu(home_university),
                        "hu_ohu": decoded["hu_ohu"] or _hu_from_quota(quota),
                        "raw_seat_code": code, "cutoff_value": pct, "cutoff_rank": rank,
                    })
                    return "ok"

                # ---- positional values across stages (skip roman markers; a stray
                #      code such as a minority 'MH' ends the positional run) ----
                values = []
                while i < n and len(values) < len(codes):
                    lj = lines[i]
                    if lj == "Stage" or _is_boundary(lj):
                        break
                    if lj in ROMAN:
                        i += 1; continue
                    if RANK_RE.match(lj):
                        rank = int(lj); pct = None
                        if i + 1 < n and PCT_RE.match(lines[i + 1]):
                            pct = float(PCT_RE.match(lines[i + 1]).group(1)); i += 1
                        values.append((rank, pct)); i += 1; continue
                    # only a DECODABLE stray code (e.g. minority 'MH') ends the run;
                    # stage labels like 'PWD' / 'I-Non' / 'VII' are skipped.
                    if _is_code_like(lj) and decode_seat(lj):
                        break
                    i += 1
                for k, code in enumerate(codes):
                    rank, pct = values[k] if k < len(values) else (None, None)
                    res = _emit(code, rank, pct)
                    if res == "vacant":
                        vacant += 1
                    elif res == "ambiguous":
                        ambiguous += 1
                        if not decode_seat(code):
                            warnings.append(f"p{pidx+1}: unknown seat code {code!r}")

                # ---- trailing inline seats (minority MI/MH etc.) ----
                while i < n and lines[i] != "Stage" and not _is_boundary(lines[i]):
                    lj = lines[i]
                    if _is_code_like(lj) and decode_seat(lj):   # decodable trailing seat
                        code2 = lj; i += 1
                        while i < n and lines[i] in ROMAN:
                            i += 1
                        rank = pct = None
                        if i < n and RANK_RE.match(lines[i]):
                            rank = int(lines[i])
                            if i + 1 < n and PCT_RE.match(lines[i + 1]):
                                pct = float(PCT_RE.match(lines[i + 1]).group(1)); i += 1
                            i += 1
                        if _emit(code2, rank, pct) == "vacant":
                            vacant += 1
                        continue
                    i += 1          # skip stage labels / leftovers (PWD, I-Non, …)
                continue

            i += 1

        if page_progress and (pidx % 25 == 0 or pidx == pages - 1):
            page_progress((pidx + 1) / pages)

    log(f"FE parser: {pages} pages, {len(rows)} rows, {ambiguous} ambiguous, "
        f"{vacant} vacant, year={year}, round={round_no}")
    return {"rows": rows, "warnings": warnings, "pages": pages,
            "year": year, "round": round_no, "ambiguous": ambiguous, "vacant": vacant}


def _hu_from_quota(quota: str | None) -> str | None:
    if not quota:
        return None
    q = quota.lower()
    if "state" in q:
        return "SL"
    if "all india" in q:
        return "AI"
    if "other than home" in q:
        return "OHU"
    if "home university" in q:
        return "HU"
    if "minority" in q:
        return "HU"
    return None

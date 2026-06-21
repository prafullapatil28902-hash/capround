"""
Dedicated parser for the Maharashtra DTE / CET Cell Direct-Second-Year (DSE)
and First-Year CAP cutoff PDFs.

These PDFs are NOT tabular — each entry is a positional block:

    1002 Government College of Engineering, Amravati (Government Autonomous)
    Choice Code : 100246610
    Course Name : Instrumentation Engineering
    GOPEN  GSC  LOPEN  LOBC  EWS          <- seat-type codes
    Stage-I
    9407 (85.92%) 16600 (82.12%) ...      <- rank (percentile%) pairs

We read the text with PyMuPDF (fitz) — ~700 pages in a few seconds — and walk
the token stream. The cutoff we store is the percentile inside the parentheses.
"""
from __future__ import annotations

import io
import re
from typing import Callable, List, Tuple

# Import the C-extension at module load (main thread). Importing fitz lazily
# inside the background ingestion thread can deadlock on the import lock, so we
# do it here once at startup and degrade gracefully if it is unavailable.
try:
    import fitz  # PyMuPDF
except ImportError:  # pragma: no cover
    fitz = None

COLLEGE_RE = re.compile(r"^(\d{4})\s+(.*?)\s*\(([^)]+)\)\s*$")
PCT_RE = re.compile(r"\((\d{1,3}(?:\.\d{1,2})?)\s*%?\)")
CAT_RE = re.compile(r"^[A-Z]{2,9}[0-9]?$")
ROUND_RE = re.compile(r"CAP\s*Round\s*(I{1,3}|\d)", re.IGNORECASE)
ROMAN = {"I": "1", "II": "2", "III": "3"}

# Map DTE seat-type code -> (our category, gender). G = general pool, L = ladies.
_CORE_MAP = {
    "OPEN": "OPEN", "SC": "SC", "ST": "ST", "OBC": "OBC", "EWS": "EWS",
    "SEBC": "SBC", "SBC": "SBC",
    "NTA": "VJ",       # VJ/DT (nomadic group A)
    "NTB": "NT-B", "NTC": "NT-C", "NTD": "NT-D",
    "NT1": "NT-B", "NT2": "NT-C", "NT3": "NT-D",
    "VJ": "VJ", "VJA": "VJ",
}
# exotic seat types we don't surface in the category dropdown
_SKIP_CORES = {"MI", "TFWS", "ORPHAN", "AI", "DEF", "PWD", "PWDOPEN", "DEFOPEN",
               "ORPHANOPEN", "EWSOPEN"}


def map_seat(code: str):
    code = code.upper()
    gender = "All"
    core = code
    if code.startswith("L") and code[1:] in _all_cores():
        gender, core = "Female", code[1:]
    elif code.startswith("G") and code[1:] in _all_cores():
        core = code[1:]
    if core in _SKIP_CORES:
        return None
    cat = _CORE_MAP.get(core)
    return (cat, gender) if cat else None


def _all_cores():
    return set(_CORE_MAP) | _SKIP_CORES


def map_college_type(raw: str) -> Tuple[str, int]:
    t = (raw or "").lower()
    autonomous = 1 if "autonomous" in t else 0
    if "un-aided" in t or "unaided" in t:
        ctype = "Private"
    elif "aided" in t:
        ctype = "Government Aided"
    elif "government" in t or "university department" in t:
        ctype = "Government"
    elif "autonomous" in t:
        ctype = "Autonomous"
    else:
        ctype = "Private"
    return ctype, autonomous


def _city_from_name(name: str) -> str | None:
    if "," in name:
        tail = name.rsplit(",", 1)[1].strip()
        # take first word group, drop trailing descriptors
        tail = re.split(r"\s{2,}|\(", tail)[0].strip()
        if 2 < len(tail) < 30:
            return tail
    return None


def looks_like_dte(first_pages_text: str) -> bool:
    t = first_pages_text.lower()
    return ("choice code" in t and "course name" in t) or "cap round" in t


def parse_dte_pdf(content: bytes, log: Callable[[str], None],
                  page_progress: Callable[[float], None] | None = None) -> dict:
    """Returns {'rows': [...], 'round': str|None, 'admission': <code>|None, 'pages': int}."""
    if fitz is None:
        log("PyMuPDF (fitz) not installed — cannot use the fast DTE parser")
        return {"rows": [], "round": None, "admission": None, "pages": 0}

    doc = fitz.open(stream=content, filetype="pdf")
    pages = doc.page_count
    rows: List[dict] = []
    col = None
    round_no = None
    admission = None

    for pidx in range(pages):
        text = doc[pidx].get_text()
        if pidx == 0 or admission is None:
            low = text.lower()
            is_dse = "direct second year" in low or "second year" in low
            is_pharm = "pharmacy" in low or "pharm" in low
            if is_pharm:
                admission = "DSE_PHARMACY" if is_dse else "FE_PHARMACY"
            elif is_dse:
                admission = "DSE_ENGINEERING"
            elif "first year" in low or "under graduate" in low:
                admission = admission or "FE_ENGINEERING"
            rm = ROUND_RE.search(text)
            if rm and round_no is None:
                g = rm.group(1).upper()
                round_no = ROMAN.get(g, g if g.isdigit() else None)

        lines = [l.strip() for l in text.splitlines() if l.strip()]
        i, n = 0, len(lines)
        while i < n:
            ln = lines[i]
            m = COLLEGE_RE.match(ln)
            if m and "Choice Code" not in ln:
                col = m.groups()  # (code, name, type)
                i += 1
                continue
            if ln.startswith("Course Name"):
                rest = ln.split(":", 1)[1].strip()
                if rest:
                    branch = rest; j = i + 1
                else:
                    branch = lines[i + 1] if i + 1 < n else ""; j = i + 2
                cats = []
                while j < n and CAT_RE.match(lines[j]) and not lines[j].startswith("Stage"):
                    cats.append(lines[j]); j += 1
                pcts = []
                while j < n and len(pcts) < len(cats):
                    lj = lines[j]
                    if COLLEGE_RE.match(lj) or lj.startswith("Course Name"):
                        break
                    if lj.startswith("Stage"):
                        j += 1; continue
                    pm = PCT_RE.search(lj)
                    if pm:
                        pcts.append(float(pm.group(1)))
                    j += 1
                if col and branch and cats and len(pcts) == len(cats):
                    ccode, cname, ctype_raw = col
                    ctype, auto = map_college_type(ctype_raw)
                    city = _city_from_name(cname)
                    for c, p in zip(cats, pcts):
                        mapped = map_seat(c)
                        if not mapped:
                            continue
                        cat, gender = mapped
                        rows.append({
                            "college_code": ccode, "college_name": cname,
                            "college_type": ctype, "autonomous": auto, "city": city,
                            "branch_name": branch, "category": cat, "gender": gender,
                            "cutoff": p,
                        })
                i = j
                continue
            i += 1

        if page_progress and (pidx % 25 == 0 or pidx == pages - 1):
            page_progress((pidx + 1) / pages)

    log(f"DTE parser: {pages} pages, {len(rows)} cutoff rows, "
        f"round={round_no}, admission={admission}")
    return {"rows": rows, "round": round_no, "admission": admission, "pages": pages}

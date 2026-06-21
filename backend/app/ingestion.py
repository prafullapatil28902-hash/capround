"""
MODULE 1 / 3 / 9 / 10 — Admin data ingestion (V2).

Parses CAP cutoff files (CSV / XLSX / PDF) into normalized rows and upserts them
into the master database. New in V2:

  * Smart file-type detection (CAP Round / Seat Matrix / Institute-wise /
    Previous Year / Unknown) and admission-type detection (FE / DSE / ...).
  * Layered PDF extraction: pdfplumber -> Camelot -> Tabula -> OCR (Tesseract),
    each tried only if available and the previous yielded no usable tables.
  * Per-file extraction logs + record counts for the debug panel.
"""
from __future__ import annotations

import io
import re
from typing import Dict, List, Tuple

import pandas as pd

from .database import db, upsert_branch, upsert_cutoff, upsert_institute
from .dte_parser import parse_dte_pdf
from .locations import normalize as normalize_location
from .models import admission_code

COLUMN_MAP = {
    "college_code": ["college code", "institute code", "code", "choice code", "inst code"],
    "college_name": ["college name", "institute name", "college", "institute", "name of institute"],
    "branch_code": ["branch code", "course code"],
    "branch_name": ["branch name", "branch", "course name", "course", "name of course"],
    "round": ["round", "cap round", "stage"],
    "category": ["category", "cat", "seat category", "reservation"],
    "gender": ["gender", "sex"],
    "hu_ohu": ["hu_ohu", "hu/ohu", "hu ohu", "seat level", "level", "home university", "type"],
    "cutoff_percentile": ["cutoff", "cutoff percentile", "percentile", "closing percentile",
                          "closing rank", "min percentile", "merit percentile", "aggregate"],
    "academic_year": ["academic year", "year", "ay"],
    "city": ["city", "place"],
    "district": ["district"],
    "college_type": ["college type", "institute type", "type of institute", "status"],
    "seats": ["seats", "intake", "total seats", "sanctioned intake"],
}


def _normalize_header(h: str) -> str:
    return re.sub(r"\s+", " ", str(h).strip().lower())


def _match_columns(df: pd.DataFrame) -> Dict[str, str]:
    found = {}
    headers = {_normalize_header(c): c for c in df.columns}
    for field, aliases in COLUMN_MAP.items():
        for alias in aliases:
            if alias in headers:
                found[field] = headers[alias]
                break
        else:
            for hnorm, orig in headers.items():
                if any(a in hnorm for a in aliases):
                    found[field] = orig
                    break
    return found


# ---------------------------------------------------------------------------
# MODULE 9 — smart detection
# ---------------------------------------------------------------------------
def detect_admission_type(filename: str, headers: List[str]) -> str:
    s = (filename + " " + " ".join(headers)).lower()
    is_dse = any(k in s for k in ["dse", "second year", "2nd year", "direct second", "diploma"])
    is_pharm = "pharm" in s
    if is_pharm:
        return "DSE_PHARMACY" if is_dse else "FE_PHARMACY"
    if is_dse:
        return "DSE_ENGINEERING"
    if "mba" in s:
        return "MBA"
    if "mca" in s:
        return "MCA"
    return "FE_ENGINEERING"


def detect_file_type(filename: str, headers: List[str]) -> str:
    s = (filename + " " + " ".join(headers)).lower()
    if "seat" in s and ("matrix" in s or "intake" in s or "sanctioned" in s):
        return "Seat Matrix"
    if "institute" in s and ("wise" in s or "cutoff" in s):
        return "Institute-wise Cutoff"
    if re.search(r"(20\d{2})", s) and any(k in s for k in ["prev", "previous", "last year"]):
        return "Previous Year Cutoff"
    if "round" in s or "cap" in s or "cutoff" in s or "percentile" in s:
        return "CAP Round File"
    return "Unknown File"


# ---------------------------------------------------------------------------
# Value cleaners
# ---------------------------------------------------------------------------
def _to_percentile(val):
    if val is None:
        return None
    s = re.sub(r"[^\d.]", "", str(val))
    if not s:
        return None
    try:
        f = float(s)
    except ValueError:
        return None
    return None if f > 100 else round(f, 4)


def _clean_category(val) -> str:
    s = str(val).strip().upper().replace(" ", "")
    return s if s else "OPEN"


# ---------------------------------------------------------------------------
# Readers — layered PDF extraction
# ---------------------------------------------------------------------------
def read_tabular(filename: str, content: bytes, log) -> List[pd.DataFrame]:
    name = filename.lower()
    if name.endswith(".csv"):
        log("CSV detected — reading with pandas")
        return [pd.read_csv(io.BytesIO(content), dtype=str, keep_default_na=False)]
    if name.endswith((".xlsx", ".xls")):
        xls = pd.read_excel(io.BytesIO(content), sheet_name=None, dtype=str)
        log(f"Excel detected — {len(xls)} sheet(s)")
        return [d.fillna("") for d in xls.values()]
    if name.endswith(".pdf"):
        return read_pdf_layered(content, log)
    raise ValueError(f"Unsupported file type: {filename}")


def read_pdf_layered(content: bytes, log) -> List[pd.DataFrame]:
    """Try extraction engines in order of fidelity, stopping at the first that works."""
    # 1. pdfplumber
    frames = _pdf_pdfplumber(content, log)
    if frames:
        return frames
    # 2. Camelot
    frames = _pdf_camelot(content, log)
    if frames:
        return frames
    # 3. Tabula
    frames = _pdf_tabula(content, log)
    if frames:
        return frames
    # 4. OCR fallback
    frames = _pdf_ocr(content, log)
    return frames


def _pdf_pdfplumber(content, log):
    try:
        import pdfplumber
    except ImportError:
        log("pdfplumber not installed — skipping")
        return []
    frames = []
    try:
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            for page in pdf.pages:
                for table in page.extract_tables() or []:
                    if not table or len(table) < 2:
                        continue
                    header = [(_normalize_header(c) if c else f"col{i}") for i, c in enumerate(table[0])]
                    frames.append(pd.DataFrame(table[1:], columns=header))
        log(f"pdfplumber extracted {len(frames)} table(s)")
    except Exception as e:  # noqa: BLE001
        log(f"pdfplumber failed: {e}")
    return frames


def _pdf_camelot(content, log):
    try:
        import camelot  # type: ignore
    except ImportError:
        log("Camelot not installed — skipping (optional extra)")
        return []
    import tempfile
    frames = []
    try:
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(content); path = tmp.name
        for flavor in ("lattice", "stream"):
            tables = camelot.read_pdf(path, pages="all", flavor=flavor)
            if tables.n:
                frames = [t.df for t in tables]
                log(f"Camelot ({flavor}) extracted {len(frames)} table(s)")
                break
    except Exception as e:  # noqa: BLE001
        log(f"Camelot failed: {e}")
    return frames


def _pdf_tabula(content, log):
    try:
        import tabula  # type: ignore
    except ImportError:
        log("Tabula not installed — skipping (optional extra, needs Java)")
        return []
    import tempfile
    try:
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(content); path = tmp.name
        dfs = tabula.read_pdf(path, pages="all", multiple_tables=True)
        log(f"Tabula extracted {len(dfs)} table(s)")
        return dfs
    except Exception as e:  # noqa: BLE001
        log(f"Tabula failed: {e}")
        return []


def _pdf_ocr(content, log):
    try:
        import pytesseract  # type: ignore
        from pdf2image import convert_from_bytes  # type: ignore
    except ImportError:
        log("OCR fallback unavailable — pytesseract/pdf2image not installed "
            "(scanned PDF cannot be parsed without OCR)")
        return []
    try:
        images = convert_from_bytes(content)
        text = "\n".join(pytesseract.image_to_string(img) for img in images)
        log(f"OCR produced {len(text)} chars; attempting line parse")
        return _parse_ocr_text(text)
    except Exception as e:  # noqa: BLE001
        log(f"OCR failed: {e}")
        return []


def _parse_ocr_text(text: str) -> List[pd.DataFrame]:
    """Best-effort: pull 'name ... percentile' lines from OCR'd text."""
    rows = []
    for line in text.splitlines():
        m = re.search(r"(.+?)\s+(\d{2}\.\d{1,4})\s*$", line.strip())
        if m and len(m.group(1)) > 4:
            rows.append({"college name": m.group(1).strip(), "cutoff percentile": m.group(2)})
    return [pd.DataFrame(rows)] if rows else []


# ---------------------------------------------------------------------------
# Ingestion driver (MODULE 10 — master DB builder)
# ---------------------------------------------------------------------------
def ingest_files(files: List[Tuple[str, bytes]], default_year="2024",
                 default_round="1", default_admission="FE_ENGINEERING", progress=None) -> dict:
    """progress(stage, pct, message) is an optional callback for the async job."""
    added = updated = skipped = 0
    file_reports = []
    all_logs: List[str] = []
    n = max(1, len(files))

    def emit(stage, i, msg):
        if progress:
            progress(stage, int(5 + (i / n) * 90), msg)

    with db() as conn:
        for i, (filename, content) in enumerate(files):
            logs: List[str] = []
            log = lambda m: logs.append(m)  # noqa: E731
            size = len(content)

            # sub-progress so the bar moves WITHIN a single (possibly huge) file
            def subprog(frac, stage="Extracting tables"):
                if progress:
                    f = max(0.0, min(1.0, frac))
                    progress(stage, int(5 + ((i + f) / n) * 90), filename)

            emit("Parsing file", i, f"Parsing {filename}…")
            recs = 0
            file_type = "Unknown File"
            adm = default_admission
            handled = False

            # ---- PDF: try the fast DTE positional parser first ----
            if filename.lower().endswith(".pdf"):
                try:
                    res = parse_dte_pdf(content, log, page_progress=lambda fr: subprog(fr, "Extracting tables"))
                except Exception as e:  # noqa: BLE001
                    res = {"rows": [], "round": None, "admission": None}
                    log(f"DTE parser error: {e}")
                if res["rows"]:
                    handled = True
                    file_type = "CAP Round File"
                    adm = res["admission"] or detect_admission_type(filename, []) or default_admission
                    rnd = res["round"] or _round_from_name(filename) or default_round
                    yr = _year_from_name(filename) or default_year
                    log(f"Detected: {file_type}; admission {adm}; round {rnd}; year {yr}")
                    emit("Building database", i, f"Saving {filename}… ({len(res['rows'])} rows)")
                    a, u, s = _ingest_dte_rows(conn, res["rows"], yr, rnd, adm)
                    added += a; updated += u; skipped += s; recs = a + u

            # ---- fallback: tabular (CSV/XLSX) or table-based PDF extraction ----
            if not handled:
                try:
                    frames = read_tabular(filename, content, log)
                except Exception as e:  # noqa: BLE001
                    file_reports.append(_freport(filename, size, "error", 0, "Unknown File",
                                                  default_admission, logs + [f"read error: {e}"]))
                    all_logs += [f"[{filename}] {m}" for m in logs]
                    continue
                headers = []
                for df in frames:
                    headers += [str(c) for c in (df.columns if df is not None else [])]
                file_type = detect_file_type(filename, headers)
                adm = detect_admission_type(filename, headers)
                # if detection only hit the generic FE_ENGINEERING fallback but the
                # admin explicitly chose another type, trust the explicit choice.
                if adm == "FE_ENGINEERING" and default_admission not in (None, "", "FE_ENGINEERING"):
                    adm = default_admission
                file_round = _round_from_name(filename) or default_round
                file_year = _year_from_name(filename) or default_year
                log(f"Detected file type: {file_type}; admission type: {adm}")
                emit("Extracting tables", i, f"Extracting {filename}…")
                for df in frames:
                    if df is None or df.empty:
                        continue
                    cols = _match_columns(df)
                    if "college_name" not in cols or "cutoff_percentile" not in cols:
                        continue
                    a, u, s = _ingest_frame(conn, df, cols, file_year, file_round, adm)
                    added += a; updated += u; skipped += s; recs += (a + u)

            status = "done" if recs > 0 else "warning"
            if recs == 0:
                log("No recognisable cutoff rows found (scanned PDF needs OCR, or unknown layout)")
            file_reports.append(_freport(filename, size, status, recs, file_type, adm, logs))
            all_logs += [f"[{filename}] {m}" for m in logs]

        emit("Building database", n, "Computing statistics…")
        inst = conn.execute("SELECT COUNT(*) c FROM institutes").fetchone()["c"]
        brn = conn.execute("SELECT COUNT(*) c FROM branches").fetchone()["c"]
        cut = conn.execute("SELECT COUNT(*) c FROM cutoffs").fetchone()["c"]
        years = [r[0] for r in conn.execute("SELECT DISTINCT academic_year FROM cutoffs")]

    return {
        "files": [f["name"] for f in file_reports],
        "file_reports": file_reports,
        "records_added": added,
        "records_updated": updated,
        "duplicates_skipped": skipped,
        "institutes": inst,
        "branches": brn,
        "cutoffs": cut,
        "academic_years": sorted(years, reverse=True),
        "logs": all_logs,
        "warnings": [f"{f['name']}: {f['logs'][-1]}" for f in file_reports if f["status"] != "done"],
    }


def _freport(name, size, status, records, file_type, adm, logs):
    return {"name": name, "size": size, "status": status, "records": records,
            "file_type": file_type, "admission_type": adm, "logs": logs}


def _ingest_dte_rows(conn, rows, year, rnd, adm):
    """Upsert parsed DTE rows. Caches college/branch ids to avoid repeat lookups."""
    added = updated = skipped = 0
    ccache: dict = {}
    bcache: dict = {}
    for r in rows:
        ck = r["college_code"]
        cid = ccache.get(ck)
        if cid is None:
            cid = upsert_institute(conn, ck, r["college_name"], r.get("city"), None,
                                   r.get("college_type"), r.get("autonomous", 0),
                                   normalized_city=normalize_location(r.get("city")))
            ccache[ck] = cid
        bn = r["branch_name"]
        bid = bcache.get(bn)
        if bid is None:
            bid = upsert_branch(conn, bn)
            bcache[bn] = bid
        res = upsert_cutoff(conn, year, adm, rnd, cid, bid,
                            r["category"], r["gender"], "SL", r["cutoff"])
        if res == "added":
            added += 1
        elif res == "updated":
            updated += 1
        else:
            skipped += 1
    return added, updated, skipped


def _ingest_frame(conn, df, cols, file_year, file_round, adm):
    added = updated = skipped = 0
    for _, row in df.iterrows():
        pct = _to_percentile(row.get(cols["cutoff_percentile"]))
        if pct is None:
            continue
        cname = str(row.get(cols["college_name"], "")).strip()
        if not cname:
            continue
        ccode = str(row.get(cols.get("college_code", ""), "")).strip() or _code_from_name(cname)
        branch = str(row.get(cols.get("branch_name", ""), "")).strip() or "General"
        bcode = str(row.get(cols.get("branch_code", ""), "")).strip() or None
        category = _clean_category(row.get(cols["category"], "OPEN")) if "category" in cols else "OPEN"
        gender = (str(row.get(cols.get("gender", ""), "")).strip() or "All").title()
        gender = "All" if gender not in ("Male", "Female") else gender
        hu_ohu = _norm_hu(str(row.get(cols.get("hu_ohu", ""), "")).strip().upper() or "HU")
        rnd = re.sub(r"[^\d]", "", str(row.get(cols.get("round", ""), "")).strip()) or file_round
        year = str(row.get(cols.get("academic_year", ""), "")).strip() or file_year
        city = str(row.get(cols.get("city", ""), "")).strip() or None
        district = str(row.get(cols.get("district", ""), "")).strip() or None
        ctype = str(row.get(cols.get("college_type", ""), "")).strip() or None

        college_id = upsert_institute(conn, ccode, cname, city, district, ctype,
                                      normalized_city=normalize_location(city))
        branch_id = upsert_branch(conn, branch, bcode)
        result = upsert_cutoff(conn, year, adm, rnd, college_id, branch_id,
                               category, gender, hu_ohu, pct)
        if result == "added":
            added += 1
        elif result == "updated":
            updated += 1
        else:
            skipped += 1
    return added, updated, skipped


def _norm_hu(v: str) -> str:
    v = v.upper()
    if "OHU" in v or "OTHER" in v:
        return "OHU"
    if v.startswith("AI") or "ALL INDIA" in v:
        return "AI"
    if "STATE" in v or v == "SL":
        return "SL"
    if "HU" in v or "HOME" in v:
        return "HU"
    return "HU"


def _code_from_name(name: str) -> str:
    return "C" + str(abs(hash(name)) % 1000000).zfill(6)


def _round_from_name(name: str):
    s = name.lower()
    m = (re.search(r"round[\s_-]?(\d)", s) or re.search(r"cap[\s_-]?(\d)", s)
         or re.search(r"\br(\d)\b", s))
    return m.group(1) if m else None


def _year_from_name(name: str):
    m = re.search(r"(20\d{2})", name)
    return m.group(1) if m else None

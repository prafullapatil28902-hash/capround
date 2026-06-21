# CAP Admission Intelligence Platform

A production-quality localhost web application for Maharashtra **CAP (Centralized
Admission Process)** candidates. Upload CAP cutoff files (or use the pre-loaded
sample dataset), enter a student profile, and instantly get an intelligent,
downloadable **Excel / PDF** report of colleges you can realistically get into —
with admission probability, recommendation ranking, cutoff-trend analysis and a
next-round cutoff prediction.

> Runs entirely on localhost. No external services required.

---

## Tech Stack

| Layer       | Technology |
|-------------|-----------|
| Frontend    | Next.js 15 (App Router), React 19, TypeScript, TailwindCSS, TanStack Table, Recharts, Zustand, Zod |
| Backend     | Python **FastAPI** + Uvicorn |
| Database    | SQLite (stdlib `sqlite3`) — schema isolated for easy PostgreSQL upgrade |
| Data        | Pandas, NumPy, OpenPyXL, pdfplumber |
| Reports     | OpenPyXL (Excel), ReportLab (PDF) |

---

## Project Structure

```
cap-admission-platform/
├── backend/
│   ├── main.py                 # FastAPI app + routes
│   ├── requirements.txt
│   ├── cap.db                  # generated SQLite database
│   └── app/
│       ├── database.py         # schema + upsert helpers (MODULE 2)
│       ├── models.py           # pydantic schemas (MODULE 3)
│       ├── ingestion.py        # PDF/XLSX/CSV parsing + normalization (MODULE 1)
│       ├── engine.py           # admission engine, optimizer, trends, prediction (MODULES 4-7)
│       ├── excel_report.py     # 9-sheet Excel generator (MODULE 10)
│       ├── pdf_report.py       # PDF generator (MODULE 11)
│       └── seed.py             # sample Maharashtra dataset
└── frontend/
    ├── app/                    # layout, page, globals
    ├── components/             # Uploader, StudentForm, Dashboard, ResultsTable, MultiSelect
    └── lib/                    # api client, zustand store, types, constants
```

---

## Quick Start

### 1. Backend (port 8000)

```bash
cd backend
pip install -r requirements.txt      # on this machine: py -m pip install -r requirements.txt
python -m app.seed                   # load the sample dataset (optional but recommended)
uvicorn main:app --reload            # on this machine: py -m uvicorn main:app --reload
```

### 2. Frontend (port 3020)

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:3020**. The frontend proxies `/api/*` to the backend at
`http://127.0.0.1:8000` (configurable via `NEXT_PUBLIC_API_URL`).

---

## V2 Highlights (DSE-first)

- **Direct Second Year Engineering (DSE)** is now a first-class admission type
  alongside First Year Engineering, Pharmacy, MBA and MCA. DSE matching compares
  the candidate's **diploma aggregate %** (not CET percentile) against
  DSE cutoffs.
- **DSE eligibility engine** — minimum diploma aggregate (45% open / 40%
  reserved), with Eligible / Possibly Eligible / Not Eligible + reasons, shown
  live on the form and on the dashboard.
- **Unlimited multi-file upload** with a per-file list (name, size, detected
  type, admission type, records, status, remove / clear all).
- **Async background ingestion** — files are processed on a worker thread; the
  UI polls a job and shows a staged progress bar (Parsing → Extracting →
  Building DB → Completed) and never freezes.
- **Layered PDF extraction** — pdfplumber → Camelot → Tabula → OCR (Tesseract),
  each tried only if available, with extraction logs surfaced in the debug panel.
- **Smart file detection** — CAP Round / Seat Matrix / Institute-wise /
  Previous Year / Unknown, plus admission-type detection from filename/headers.
- **Bulk analysis** — upload once, build the master DB, then analyse unlimited
  student profiles without re-uploading.
- **Admin Debug Panel** — DB stats, records by admission type / round, last-job
  file reports, processing time and logs.
- **Excel** now leads with a **Student Profile** sheet (admission type, diploma
  details, eligibility, preferences) before the Executive Summary.
- Toast notifications, validation messages and WAL + indexed SQLite for scale.

> Optional PDF extractors (Camelot/Tabula/Tesseract) need system deps
> (Ghostscript / Java / the Tesseract & Poppler binaries). They are commented in
> `requirements.txt`; without them, digital PDFs still parse via pdfplumber and
> scanned PDFs report a clear "needs OCR" warning rather than failing silently.

## Modules

1. **Admin Data Ingestion** — drag-drop PDF/XLSX/CSV; heuristic column matching,
   normalization, de-duplication, ingestion summary (added / updated / skipped).
2. **Master Cutoff Database** — `institutes`, `branches`, `cutoffs`, `seat_matrix`.
3. **Student Input Form** — percentile, category, candidate type, home university,
   searchable multi-select branches & locations, college type, priority radio.
4. **Admission Engine** — `gap = percentile − cutoff`, classification
   (Very Safe / Safe / Moderate / Risky / Dream), probability %, recommendation
   & confidence scores.
5. **Option Form Optimizer** — auto-generates the CAP preference list
   (Dream → Moderate → Safe → Very Safe).
6. **Cutoff Trend Analysis** — R1 → R2 → R3 movement, %, Increasing/Decreasing/Stable.
7. **Prediction Engine** — next-round cutoff via weighted blend of latest value,
   inter-round movement and mean (with a probability band).
8. **Dashboard** — summary cards + chance / branch / city distributions + trend chart.
9. **Results Table** — sort, search, filter, paginate, color-coded probability.
10. **Excel Report** — `CAP_Admission_Report.xlsx`: Executive Summary, Recommended,
    Very Safe, Safe, Moderate, Risky, Dream, CAP Option Form, Trend Analysis —
    with frozen headers, auto width and conditional formatting.
11. **PDF Report** — profile, summary, top recommendations, suggested option form.

---

## Uploading your own cutoff files

The ingester recognises common DTE/MahaDBT column headers (College Name/Code,
Branch, Category, HU/OHU, Cutoff Percentile, Round, Year). Round and academic
year are also inferred from the file name (e.g. `CAP_Round_2_2024.xlsx`). Digital
(text-based) PDFs are parsed with pdfplumber; scanned PDFs require OCR (optional
extras listed in `requirements.txt`).

---

## Notes for this machine

- Python is invoked as **`py`** (not `python`): `py -m pip ...`, `py -m uvicorn ...`.
- Node is on PATH (`node -v`). Frontend dev port is **3020**.
- The Excel/PDF report generation and 14,400-row sample analysis run in well
  under the 5-second target.

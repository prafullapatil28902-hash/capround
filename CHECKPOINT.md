# CAP Admission Intelligence Platform — Project Checkpoint

_Date: 2026-06-19 · Status: multi-admission-type upgrade in progress (phased)_
_Backup of pre-upgrade state: `_backups/cap-admission-platform_2026-06-19_pre-multitype/`_

---

## 1. Completed phases

| Phase | Scope | Status |
|---|---|---|
| **V1** | Core platform: ingestion, admission engine, dashboard, results table, Excel/PDF reports, DSE seed | ✅ done |
| **V2** | DSE-first: admission_type dimension, eligibility engine, async job ingestion w/ progress, smart file detection, debug panel | ✅ done |
| **V2.1** | Real DTE **DSE** PDF parser (PyMuPDF positional) — loaded CAP1+CAP2 DSE (21,545 rows) | ✅ done |
| **V2.2** | Location Normalization Engine (raw + normalized city, alias search, backfill) | ✅ done |
| **V3 / Phase 1** | Admission-type **registry** + mandatory **isolation layer** + legacy code migration + isolation tests | ✅ done |
| **V3 / Phase 2A** | Additive schema expansion: `users`, `student_profiles`, `ingestion_files`, `review_queue`, +8 cutoff metadata cols | ✅ done |
| **V3 / FE parser** | FE Engineering parser built + validated (preview only) on CAP 1/2/3 FE | ✅ done |
| **V3 / FE ingestion** | FE data ingested under `FE_ENGINEERING` (84,141 rows), isolated, deduped, DSE untouched | ✅ done |

---

## 2. Current database schema (SQLite `backend/cap.db`)

```
institutes (714)        id, college_code*, college_name, city(raw), normalized_city,
                        district, college_type, autonomous, naac_grade
branches (109)          id, branch_code, branch_name*, degree
cutoffs (105,686)       id, academic_year, admission_type, round, college_id→inst,
                        branch_id→branch, category, sub_category, quota, gender,
                        home_university, region, hu_ohu, cutoff_percentile,
                        cutoff_rank, raw_seat_code, source_file_id, needs_review
                        UNIQUE(academic_year, admission_type, round, college_id,
                               branch_id, category, sub_category, quota, gender, hu_ohu)
seat_matrix (0)         id, academic_year, admission_type, college_id, branch_id,
                        seat_type, seats
ingestion_files (3)     id, filename, admission_type, academic_year, detected_rounds,
                        status, rows_added, rows_updated, rows_skipped, rows_flagged,
                        uploaded_at
review_queue (0)        id, source_file_id, raw_row, reason, suggested_values,
                        status, created_at
users (0)               id, email*, password_hash, name, role, plan, created_at
student_profiles (0)    id, user_id, name, mobile, email, gender, category,
                        sub_category, home_university, region, minority, tfws,
                        defence, pwd, ews, percentile, cet_score, diploma_percentage,
                        diploma_college, diploma_board, diploma_branch, diploma_year,
                        admission_route, selected_admission_type, created_at, updated_at
```
`*` = UNIQUE. `users`, `student_profiles`, `review_queue`, `seat_matrix` are schema-only (empty).
Indexes on cutoffs: lookup(admission_type,year,category,hu_ohu,pct), college, branch, group.

---

## 3. Admission types supported (registry: `app/admission_types.py`)

| Code | Label | score_kind | Active | Data loaded |
|---|---|---|---|---|
| FE_ENGINEERING | First Year Engineering | percentile | ✅ | ✅ 84,141 rows |
| DSE_ENGINEERING | Direct Second Year Engineering | diploma_pct | ✅ | ✅ 21,545 rows |
| FE_PHARMACY | First Year Pharmacy | percentile | ✅ | ❌ none yet |
| DSE_PHARMACY | Direct Second Year Pharmacy | diploma_pct | ❌ future | — |
| MBA | MBA | percentile | ❌ future | — |
| MCA | MCA | percentile | ❌ future | — |

Adding a new type = 1 registry entry + 1 parser (no other module changes).

---

## 4. Total row counts by admission type

```
DSE_ENGINEERING   21,545   (rounds 1, 2 · year 2025)
FE_ENGINEERING    84,141   (rounds 1, 2, 3 · year 2025)
-------------------------
cutoffs total    105,686
institutes           714   (FE 5-digit codes + DSE 4-digit codes are separate rows)
branches             109
```
Rounds are detected dynamically per type (no hardcoding).

---

## 5. Implemented modules (`backend/app/`)

| Module | Purpose |
|---|---|
| `admission_types.py` | Registry: codes, labels, score_kind, active flag, legacy map, `require_code` |
| `data_access.py` | ★ Isolation layer — every cutoff read requires admission_type |
| `database.py` | Schema, migrations (`_migrate`, `_migrate_admission_codes`, `_widen_cutoffs_unique`), backfill, upserts, WAL |
| `models.py` | Pydantic StudentProfile (+contact/diploma fields), registry adapter |
| `engine.py` | Admission engine: gap classification, probability, recommendation, trends, prediction |
| `eligibility.py` | DSE diploma eligibility (45% open / 40% reserved) |
| `dte_parser.py` | **DSE** PDF parser (PyMuPDF positional) |
| `fe_parser.py` | **FE Engineering** PDF parser (seat codes, multi-stage, minority, sub-cat) |
| `fe_ingest.py` | FE ingestion (atomic, isolated, deduped, ingestion_files tracking) |
| `ingestion.py` | Generic CSV/XLSX/PDF ingestion + smart detection + async progress |
| `jobs.py` | In-memory threaded ingestion jobs (progress polling) |
| `locations.py` | Location Normalization Engine + alias search |
| `excel_report.py` | 9-sheet Excel (Student Profile + Executive Summary + bands + option form + trends) |
| `pdf_report.py` | PDF report |
| `seed.py` | Sample dataset generator (FE+DSE) |
| `main.py` | FastAPI routes |
| `tests/test_isolation.py` | 16 isolation tests · `preview_fe.py`, `ingest_fe.py` runners |

**Frontend (`frontend/`)** — Next.js 15: Uploader, StudentForm (admission type + diploma + live eligibility), Dashboard (cards+charts), ResultsTable, DebugPanel, MultiSelect (alias-aware), Toast. Currently still single-flow (no login/multi-step yet).

---

## 6. Pending modules (designed, NOT built)

- **Auth** (`auth/` — real email+password login, hashing) — approved, not started.
- **FE Pharmacy parser** — approved-next, not started (needs sample PDF).
- **DSE Pharmacy / MBA / MCA** parsers — future.
- **Future-ready (design only, no tables):** `college_contacts`; profile **locking** (lock score/percentile after paid prediction, admin override); `prediction_history` audit trail (why a recommendation was generated); subscriptions/payments.
- **Prediction Safe/Moderate/Dream bucketing** + per-college **historical-cutoff** display (currently engine uses Very Safe/Safe/Moderate/Risky/Dream).
- **Frontend multi-step flow:** Login → Profile → Admission-type select (remembered) → Dashboard.

---

## 7. Pending tasks (next sessions, in suggested order)

1. **FE Pharmacy parser** + preview validation (await PDF), then isolated ingestion.
2. **Auth**: users login, hashed passwords, session; gate the app.
3. **Profile V2 wiring**: persist expanded student_profiles; remember selected admission type.
4. **Prediction surface**: map engine output to Safe / Moderate / Dream; attach historical cutoffs per college (per-type rounds only).
5. **Frontend**: login page, expanded profile form, admission-type selector, dashboard with cutoff history, exports including profile + history.
6. **Ingestion UX**: wire FE/Pharmacy parsers into the async job + review_queue surfacing in Debug panel.
7. **Future-ready tables** when those features start (contacts, locking, prediction_history, subscriptions/payments).

---

## 8. Important architectural decisions

- **Single-table isolation**: one `cutoffs` table; isolation enforced by a data-access layer where `admission_type` is a REQUIRED arg (`require_code` raises on missing/unknown). Proven by 16 isolation tests + cross-type rejection. (Chosen over physically separate tables.)
- **Admission-type registry** is the single source of truth → linear scalability.
- **Namespaced codes** `FE_ENGINEERING` / `DSE_ENGINEERING` / `FE_PHARMACY` (migrated from legacy `FE`/`DSE`/`PHARM`).
- **Wide UNIQUE key** (incl. sub_category + quota) because FE rows legitimately differ by reservation sub-category and quota group; migration rebuilt the table copying DSE rows verbatim.
- **PyMuPDF (fitz)** for PDF text (fast, ~700–1600 pp in seconds); `import fitz` at module top to avoid worker-thread import deadlock.
- **Parser philosophy: never guess** — undecodable/missing rows are flagged/skipped, not invented; vacant seats excluded.
- **Real login required** (approved) but not yet implemented; payment/credential handling will stay out of scope (user performs those).
- **Phase-by-phase with checkpoints** — no auto-advance to the next phase.

---

## 9. Known assumptions & caveats

- **Region** is not a separate field in FE/DSE CAP PDFs — derived from Home University (≈32% of FE rows have no mapped region → null). Carried by `home_university`.
- **FE vs DSE college identity**: FE uses 5-digit codes, DSE 4-digit → same physical college appears as two `institutes` rows. Acceptable; does not affect isolation. (Could later be unified via a college master.)
- **Duplicates** in FE source PDFs (1,167) were real repeated seat rows; deduped on the wide key.
- **`cutoff_percentile`** column stores the percentile for all types; FE also has `cutoff_rank`. DSE has no rank (null).
- **Optional PDF extractors** (Camelot/Tabula/Tesseract OCR) are not installed; digital PDFs parse via PyMuPDF/pdfplumber, scanned PDFs would need OCR.
- **Minority seats** (`MI`/`MH`) parsed best-effort; small volume.
- **Data year**: only 2025 (FE+DSE 2025-26) currently loaded.
- **No git repo**; Python invoked as `py`; backend run with `py -m uvicorn main:app --port 8000`, frontend port 3020.
- When iterating the backend, kill ALL `Python312` processes before restart (a stale `--reload` parent can hold port 8000 and serve old code).

---

## 10. How to run

```
# backend
cd cap-admission-platform/backend
py -m pip install -r requirements.txt
py -m uvicorn main:app --port 8000

# frontend
cd cap-admission-platform/frontend
npm install && npm run dev      # http://localhost:3020

# verification
py -m tests.test_isolation      # 16 isolation tests
py preview_fe.py "<FE pdf>"     # FE parser preview (no DB writes)
```

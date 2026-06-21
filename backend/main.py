"""
CAP Admission Intelligence Platform — FastAPI backend (V2).

Run:
    pip install -r requirements.txt
    python -m app.seed
    uvicorn main:app --reload
"""
from __future__ import annotations

import os
import time

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from app import auth as authlib
from app import config
from app import mailer
from app import payments as paylib
from app import plans as planlib
from app.ratelimit import rate_limiter
from app.database import backfill_normalized_city, db, init_db
from app.eligibility import eligibility_for
from app.locations import CANONICAL, order_key, search_aliases
from app.models import (ApprovePaymentRequest, LoginRequest, PasswordResetConfirm,
                        PasswordResetRequest, RegisterRequest, RejectPaymentRequest,
                        VerifyEmailRequest)
from app.engine import run_analysis
from app.excel_report import build_excel
from app.ingestion import ingest_files
from app.jobs import create_job, get_job, start_ingest_job
from app.models import (ADMISSION_TYPE_LABELS, ADMISSION_TYPE_MAP, StudentProfile,
                        admission_code)
from app.pdf_report import build_pdf

app = FastAPI(title="CAP Admission Intelligence Platform", version="2.0.0")

# CORS is restricted to the configured frontend origin(s). In production an
# empty/ wildcard origin list is refused at startup (see app/config.validate()).
# Bearer tokens travel in the Authorization header (not cookies), so credentials
# are not enabled.
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

_STATE = {"last_job": None, "started": time.time()}


@app.on_event("startup")
def _startup():
    config.log_startup()   # validate config; fatal in prod on unsafe settings
    init_db()
    with db() as conn:
        purged = authlib.purge_expired_sessions(conn)
        purged_tok = authlib.purge_expired_auth_tokens(conn)
    if purged or purged_tok:
        print(f"[STARTUP] purged {purged} expired session(s), "
              f"{purged_tok} expired token(s)")


# ---------------------------------------------------------------------------
# Auth helpers / dependencies (defined early so admin-only routes below can use
# them). Bearer token -> session -> user; admin routes additionally require the
# user's role to be 'admin'.
# ---------------------------------------------------------------------------
def _token(authorization: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


def current_user(authorization: str | None = Header(None)) -> dict | None:
    tok = _token(authorization)
    if not tok:
        return None
    with db() as conn:
        return authlib.user_for_token(conn, tok)


def require_user(authorization: str | None = Header(None)) -> dict:
    u = current_user(authorization)
    if not u:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return u


def require_admin(authorization: str | None = Header(None)) -> dict:
    """Gate dataset-management, ingestion and destructive endpoints. Requires an
    authenticated session whose user has role='admin' (granted out-of-band via
    `py -m app.make_admin <email>`)."""
    u = require_user(authorization)
    if u.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin privileges required.")
    return u


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/admission-types")
def admission_types():
    """Active admission types from the registry (drives the UI dropdown)."""
    from app.admission_types import active_types
    return {"admission_types": active_types()}


# ---------------------------------------------------------------------------
# MODULE 1 / 2 — ingestion (async job + sync fallback)
# ---------------------------------------------------------------------------
@app.post("/api/ingest/start")
async def ingest_start(files: list[UploadFile] = File(...),
                       default_year: str = Form("2024"),
                       default_round: str = Form("1"),
                       admission_type: str = Form("First Year Engineering"),
                       admin: dict = Depends(require_admin)):
    payload = [(f.filename, await f.read()) for f in files]
    job_id = create_job()
    _STATE["last_job"] = job_id
    start_ingest_job(job_id, payload, default_year, default_round, admission_code(admission_type))
    return {"job_id": job_id, "files": [f.filename for f in files]}


@app.get("/api/ingest/status/{job_id}")
def ingest_status(job_id: str, admin: dict = Depends(require_admin)):
    job = get_job(job_id)
    if not job:
        return {"status": "not_found"}
    return job


@app.post("/api/ingest")
async def ingest(files: list[UploadFile] = File(...),
                 default_year: str = Form("2024"),
                 default_round: str = Form("1"),
                 admission_type: str = Form("First Year Engineering"),
                 admin: dict = Depends(require_admin)):
    """Synchronous ingestion (kept for scripts / small uploads)."""
    payload = [(f.filename, await f.read()) for f in files]
    return ingest_files(payload, default_year=default_year, default_round=default_round,
                        default_admission=admission_code(admission_type))


# ---------------------------------------------------------------------------
# MODULE 2 — stats / lookups
# ---------------------------------------------------------------------------
@app.get("/api/stats")
def stats():
    with db() as conn:
        def one(sql):
            return conn.execute(sql).fetchone()[0]
        years = [r[0] for r in conn.execute(
            "SELECT DISTINCT academic_year FROM cutoffs ORDER BY academic_year DESC")]
        branches = [r[0] for r in conn.execute("SELECT branch_name FROM branches ORDER BY branch_name")]
        present = [r[0] for r in conn.execute(
            "SELECT DISTINCT normalized_city FROM institutes "
            "WHERE normalized_city IS NOT NULL AND normalized_city != ''")]
        # canonical cities first (in list order), then any other present cities A-Z
        cities = sorted(present, key=lambda c: (order_key(c), c))
        adm_rows = conn.execute(
            "SELECT admission_type, COUNT(*) c FROM cutoffs GROUP BY admission_type").fetchall()
        return {
            "institutes": one("SELECT COUNT(*) FROM institutes"),
            "branches": one("SELECT COUNT(*) FROM branches"),
            "cutoffs": one("SELECT COUNT(*) FROM cutoffs"),
            "years": years,
            "branch_list": branches,
            "city_list": cities,
            "location_aliases": search_aliases(),
            "admission_types": {ADMISSION_TYPE_LABELS.get(r["admission_type"], r["admission_type"]): r["c"]
                                for r in adm_rows},
        }


@app.get("/api/locations")
def locations():
    """Canonical city list + alias keywords (for alias-aware search in the UI)."""
    return {"canonical": CANONICAL, "aliases": search_aliases()}


@app.post("/api/locations/renormalize")
def renormalize(admin: dict = Depends(require_admin)):
    """Recompute normalized_city for every institute (e.g. after a rule update)."""
    n = backfill_normalized_city(force=True)
    return {"status": "ok", "rows_renormalized": n}


@app.delete("/api/data")
def clear_data(admin: dict = Depends(require_admin)):
    with db() as conn:
        for t in ("cutoffs", "seat_matrix", "branches", "institutes"):
            conn.execute(f"DELETE FROM {t}")
    return {"status": "cleared"}


# ---------------------------------------------------------------------------
# MODULE 14 — debug panel
# ---------------------------------------------------------------------------
@app.get("/api/debug")
def debug(admin: dict = Depends(require_admin)):
    with db() as conn:
        def one(sql):
            return conn.execute(sql).fetchone()[0]
        by_type = conn.execute(
            """SELECT admission_type, COUNT(*) c FROM cutoffs GROUP BY admission_type""").fetchall()
        by_round = conn.execute(
            """SELECT round, COUNT(*) c FROM cutoffs GROUP BY round ORDER BY round""").fetchall()
        last = get_job(_STATE["last_job"]) if _STATE["last_job"] else None
        database = {
            "institutes": one("SELECT COUNT(*) FROM institutes"),
            "branches": one("SELECT COUNT(*) FROM branches"),
            "cutoffs": one("SELECT COUNT(*) FROM cutoffs"),
            "by_admission_type": {r["admission_type"]: r["c"] for r in by_type},
            "by_round": {r["round"]: r["c"] for r in by_round},
        }
    return {
        "uptime_seconds": round(time.time() - _STATE["started"], 1),
        "database": database,
        "last_job": last,
    }


# ---------------------------------------------------------------------------
# Admin Panel + Dataset Management
# ---------------------------------------------------------------------------
@app.get("/api/admin/overview")
def admin_overview(admin: dict = Depends(require_admin)):
    import json as _json
    from app.admission_types import label_of
    with db() as conn:
        def one(sql, *a):
            return conn.execute(sql, a).fetchone()[0]

        # ingestion history (source files + upload dates)
        files = [dict(r) for r in conn.execute(
            "SELECT * FROM ingestion_files ORDER BY uploaded_at DESC")]
        for f in files:
            try:
                f["detected_rounds_list"] = _json.loads(f.get("detected_rounds") or "[]")
            except Exception:
                f["detected_rounds_list"] = []

        # datasets grouped by admission_type / year / round
        datasets = []
        for r in conn.execute(
            "SELECT admission_type, academic_year, round, COUNT(*) c, "
            "COUNT(DISTINCT college_id) col, COUNT(DISTINCT branch_id) br "
            "FROM cutoffs GROUP BY admission_type, academic_year, round "
            "ORDER BY admission_type, academic_year, round"):
            at, yr, rnd = r["admission_type"], r["academic_year"], r["round"]
            srcs = sorted({f["filename"] for f in files
                           if f["admission_type"] == at and rnd in f["detected_rounds_list"]})
            uploads = [f["uploaded_at"] for f in files
                       if f["admission_type"] == at and rnd in f["detected_rounds_list"]]
            datasets.append({
                "admission_type": at, "admission_label": label_of(at),
                "academic_year": yr, "round": rnd,
                "rows": r["c"], "colleges": r["col"], "branches": r["br"],
                "source_files": srcs, "upload_date": max(uploads) if uploads else None,
            })

        # review queue
        review_count = one("SELECT COUNT(*) FROM review_queue")
        review_rows = [dict(r) for r in conn.execute(
            "SELECT id, source_file_id, reason, status, created_at FROM review_queue "
            "ORDER BY id DESC LIMIT 100")]

        # statistics
        stats = {
            "institutes": one("SELECT COUNT(*) FROM institutes"),
            "branches": one("SELECT COUNT(*) FROM branches"),
            "cutoffs": one("SELECT COUNT(*) FROM cutoffs"),
            "admission_types": one("SELECT COUNT(DISTINCT admission_type) FROM cutoffs"),
            "academic_years": [x[0] for x in conn.execute(
                "SELECT DISTINCT academic_year FROM cutoffs ORDER BY academic_year DESC")],
            "by_admission_type": {label_of(r[0]): r[1] for r in conn.execute(
                "SELECT admission_type, COUNT(*) FROM cutoffs GROUP BY admission_type")},
        }

        # ---- dataset health checks ----
        checks = []

        def chk(name, ok, detail, warn=False):
            checks.append({"name": name, "status": "ok" if ok else ("warn" if warn else "error"),
                           "detail": detail})

        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        chk("Database integrity", integrity == "ok", integrity)
        fk = conn.execute("PRAGMA foreign_key_check").fetchall()
        chk("Foreign-key consistency", not fk, f"{len(fk)} broken reference(s)" if fk else "no broken references")
        needs_review = one("SELECT COUNT(*) FROM cutoffs WHERE needs_review=1")
        chk("Rows flagged for review", needs_review == 0,
            f"{needs_review} flagged" if needs_review else "none", warn=True)
        missing_cut = one("SELECT COUNT(*) FROM cutoffs WHERE cutoff_percentile IS NULL")
        chk("Cutoff values present", missing_cut == 0, f"{missing_cut} missing" if missing_cut else "all present")
        orphan_c = one("SELECT COUNT(*) FROM cutoffs c LEFT JOIN institutes i ON i.id=c.college_id WHERE i.id IS NULL")
        orphan_b = one("SELECT COUNT(*) FROM cutoffs c LEFT JOIN branches b ON b.id=c.branch_id WHERE b.id IS NULL")
        chk("No orphan college/branch refs", orphan_c == 0 and orphan_b == 0,
            f"{orphan_c} college, {orphan_b} branch orphans" if (orphan_c or orphan_b) else "all linked")
        dup = conn.execute(
            "SELECT COUNT(*) FROM (SELECT academic_year,admission_type,round,college_id,branch_id,"
            "COALESCE(branch_code,''),category,COALESCE(sub_category,''),COALESCE(quota,''),gender,hu_ohu,"
            "COALESCE(raw_seat_code,''),COUNT(*) n FROM cutoffs GROUP BY 1,2,3,4,5,6,7,8,9,10,11,12 HAVING n>1)").fetchone()[0]
        chk("No duplicate cutoff rows", dup == 0, f"{dup} duplicate identities" if dup else "unique")
        unnorm = one("SELECT COUNT(*) FROM institutes WHERE normalized_city IS NULL OR normalized_city=''")
        chk("Location normalization coverage", unnorm == 0,
            f"{unnorm} institutes without a normalized city" if unnorm else "all normalized", warn=True)

        return {
            "datasets": datasets, "ingestion_history": files,
            "review": {"count": review_count, "rows": review_rows},
            "statistics": stats, "health": checks,
        }


@app.post("/api/admin/rebuild")
def admin_rebuild(admin: dict = Depends(require_admin)):
    """Non-destructive rebuild of DERIVED data: re-normalize locations, re-apply
    schema/migrations, run integrity check. (Raw PDFs are not stored, so a full
    re-ingest requires re-uploading the source files.)"""
    init_db()
    renorm = backfill_normalized_city(force=True)
    with db() as conn:
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        cutoffs = conn.execute("SELECT COUNT(*) FROM cutoffs").fetchone()[0]
    return {"status": "ok", "locations_renormalized": renorm,
            "integrity": integrity, "cutoffs": cutoffs}


# ---------------------------------------------------------------------------
# Authentication + user accounts
# ---------------------------------------------------------------------------
def _send_verification(conn, user: dict) -> str | None:
    """Issue a verification token, email it, and return the raw link only when
    dev-link exposure is enabled (localhost testing). None otherwise."""
    raw = authlib.issue_auth_token(conn, user["id"], "verify_email",
                                   config.VERIFY_TOKEN_TTL_HOURS)
    link = mailer.send_verification(user["email"], raw, user.get("name"))
    return link if config.EXPOSE_DEV_LINKS else None


@app.post("/api/auth/register", dependencies=[Depends(rate_limiter("register"))])
def register(req: RegisterRequest):
    with db() as conn:
        if authlib.email_exists(conn, req.email):
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
        user = authlib.create_user(conn, req.email, req.password, req.name)
        token = authlib.create_session(conn, user["id"])
        dev_link = _send_verification(conn, user)
    return {"token": token, "user": user, "profile": None,
            "verification_sent": True, "dev_verify_link": dev_link}


@app.post("/api/auth/verify-email",
          dependencies=[Depends(rate_limiter("verify_email"))])
def verify_email(req: VerifyEmailRequest):
    with db() as conn:
        user_id = authlib.consume_auth_token(conn, req.token, "verify_email")
        if not user_id:
            raise HTTPException(status_code=400,
                                detail="This verification link is invalid or has expired.")
        authlib.set_email_verified(conn, user_id)
    return {"status": "verified"}


@app.post("/api/auth/resend-verification",
          dependencies=[Depends(rate_limiter("resend_verification"))])
def resend_verification(user: dict = Depends(require_user)):
    if user.get("email_verified"):
        return {"status": "already_verified"}
    with db() as conn:
        dev_link = _send_verification(conn, user)
    return {"status": "sent", "dev_verify_link": dev_link}


@app.post("/api/auth/request-password-reset",
          dependencies=[Depends(rate_limiter("password_reset_request"))])
def request_password_reset(req: PasswordResetRequest):
    # Always returns 200 with a generic message so the endpoint cannot be used to
    # enumerate which emails have accounts. A token is issued only if the account
    # actually exists.
    dev_link = None
    with db() as conn:
        user = authlib.user_by_email(conn, req.email)
        if user:
            raw = authlib.issue_auth_token(conn, user["id"], "password_reset",
                                           config.RESET_TOKEN_TTL_HOURS)
            link = mailer.send_password_reset(user["email"], raw, user.get("name"))
            if config.EXPOSE_DEV_LINKS:
                dev_link = link
    return {"status": "ok",
            "message": "If an account exists for that email, a reset link has been sent.",
            "dev_reset_link": dev_link}


@app.post("/api/auth/reset-password",
          dependencies=[Depends(rate_limiter("password_reset"))])
def reset_password(req: PasswordResetConfirm):
    with db() as conn:
        user_id = authlib.consume_auth_token(conn, req.token, "password_reset")
        if not user_id:
            raise HTTPException(status_code=400,
                                detail="This reset link is invalid or has expired.")
        authlib.update_password(conn, user_id, req.new_password)
        # Security: a password change invalidates all existing sessions so any
        # stolen token is rendered useless. The user signs in with the new one.
        killed = authlib.delete_user_sessions(conn, user_id)
    return {"status": "reset", "sessions_invalidated": killed}


@app.post("/api/auth/login", dependencies=[Depends(rate_limiter("login"))])
def login(req: LoginRequest):
    with db() as conn:
        user = authlib.authenticate(conn, req.email, req.password)
        if not user:
            raise HTTPException(status_code=401, detail="Invalid email or password.")
        token = authlib.create_session(conn, user["id"])
        profile = authlib.load_profile(conn, user["id"])
        info = planlib.user_plan_info(conn, user["id"])
    return {"token": token, "user": {**user, "plan": info["plan"]}, "profile": profile, "plan": info}


@app.post("/api/auth/logout")
def logout(authorization: str | None = Header(None)):
    tok = _token(authorization)
    if tok:
        with db() as conn:
            authlib.delete_session(conn, tok)
    return {"status": "ok"}


@app.get("/api/auth/me")
def me(user: dict = Depends(require_user)):
    with db() as conn:
        profile = authlib.load_profile(conn, user["id"])
        info = planlib.user_plan_info(conn, user["id"])
        usage = planlib.usage_summary(conn, user["id"])
        lock = planlib.profile_lock_state(conn, user["id"])
    return {"user": {**user, "plan": info["plan"]}, "profile": profile,
            "plan": info, "usage": usage, "lock": lock}


@app.post("/api/profile/save")
def save_profile(profile: StudentProfile, user: dict = Depends(require_user)):
    with db() as conn:
        lock = planlib.profile_lock_state(conn, user["id"])
        if lock["locked"] and user.get("role") != "admin":
            existing = authlib.load_profile(conn, user["id"]) or {}
            data = profile.model_dump()
            changed = [f for f in lock["locked_fields"]
                       if (data.get(f) or None) != (existing.get(f) or None)]
            if changed:
                raise HTTPException(status_code=423, detail=(
                    f"Locked after a premium prediction: {', '.join(changed)}. "
                    f"These cannot be edited — an admin override is required."))
        authlib.save_profile(conn, user["id"], profile.model_dump())
    return {"status": "saved"}


# ---------------------------------------------------------------------------
# Subscription plans (architecture only — no payment gateway)
# ---------------------------------------------------------------------------
@app.get("/api/plan")
def plan_status(user: dict = Depends(require_user)):
    with db() as conn:
        info = planlib.user_plan_info(conn, user["id"])
        usage = planlib.usage_summary(conn, user["id"])
        lock = planlib.profile_lock_state(conn, user["id"])
    return {**info, "usage": usage, "lock": lock, "plans": planlib.PLANS}


@app.post("/api/plan/upgrade")
def plan_upgrade(user: dict = Depends(require_user)):
    # NOTE: no payment gateway — this is the placeholder a Razorpay/Stripe flow
    # will replace. It simply marks the account premium for PREMIUM_DAYS.
    # Gated by config: a self-serve upgrade with no payment is a free-premium
    # bypass, so it is disabled in production (CAP_ALLOW_DEMO_UPGRADE) until the
    # real gateway ships.
    if not config.ALLOW_DEMO_UPGRADE:
        raise HTTPException(status_code=403, detail=(
            "Self-serve upgrade is disabled. Premium will be available once "
            "payment is enabled."))
    # Verification gate: a Premium upgrade requires a verified email (admins are
    # exempt). Keeps paid accounts tied to a confirmed address.
    if not user.get("email_verified") and user.get("role") != "admin":
        raise HTTPException(status_code=403, detail=(
            "Please verify your email address before upgrading to Premium."))
    with db() as conn:
        info = planlib.set_plan(conn, user["id"], "premium")
        planlib.log_usage(conn, user["id"], "premium", "upgrade", "manual-no-payment")
    return {"status": "ok", "note": "Demo upgrade — no payment processed.", **info}


@app.post("/api/plan/downgrade")
def plan_downgrade(user: dict = Depends(require_user)):
    with db() as conn:
        info = planlib.set_plan(conn, user["id"], "free")
        planlib.log_usage(conn, user["id"], "free", "downgrade", "")
    return {"status": "ok", **info}


# ---------------------------------------------------------------------------
# Manual payment workflow (Google Pay / UPI) — no payment gateway
# ---------------------------------------------------------------------------
@app.get("/api/payment/info")
def payment_info(user: dict = Depends(require_user)):
    with db() as conn:
        latest = paylib.latest_for_user(conn, user["id"])
        plan = planlib.user_plan_info(conn, user["id"])
    return {**paylib.payment_info(), "qr_url": "/api/payment/qr.svg",
            "latest_request": latest, "plan": plan["plan"],
            "email_verified": bool(user.get("email_verified"))}


@app.get("/api/payment/qr.svg")
def payment_qr():
    return Response(content=paylib.qr_svg(), media_type="image/svg+xml",
                    headers={"Cache-Control": "no-store"})


@app.get("/api/payment/my")
def payment_my(user: dict = Depends(require_user)):
    with db() as conn:
        return {"requests": paylib.list_for_user(conn, user["id"])}


@app.post("/api/payment/submit",
          dependencies=[Depends(rate_limiter("payment_submit"))])
async def payment_submit(utr: str = Form(...),
                         note: str = Form(""),
                         screenshot: UploadFile | None = File(None),
                         user: dict = Depends(require_user)):
    # A Premium payment requires a verified email (consistent with the upgrade
    # gate) and processing money is manual — this only files a review request.
    if not user.get("email_verified") and user.get("role") != "admin":
        raise HTTPException(status_code=403,
                            detail="Please verify your email address before submitting a payment.")
    if not paylib.valid_utr(utr):
        raise HTTPException(status_code=400,
                            detail="Enter a valid UTR / transaction reference (8–30 letters/digits).")
    shot = None
    if screenshot is not None and screenshot.filename:
        shot = (screenshot.filename, await screenshot.read())
    with db() as conn:
        if planlib.effective_plan(user) == "premium":
            raise HTTPException(status_code=409, detail="You already have an active Premium plan.")
        if paylib.has_pending(conn, user["id"]):
            raise HTTPException(status_code=409,
                                detail="You already have a payment under review. Please wait for it to be processed.")
        try:
            req = paylib.create_request(conn, user["id"], utr, note, shot)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        planlib.log_usage(conn, user["id"], planlib.effective_plan(user), "payment_submitted", utr.strip())
    return {"status": "submitted", "request": req}


@app.get("/api/admin/payments")
def admin_payments(status: str | None = None, admin: dict = Depends(require_admin)):
    with db() as conn:
        return {"requests": paylib.admin_list(conn, status), "counts": paylib.counts(conn)}


@app.get("/api/admin/payments/{req_id}/screenshot")
def admin_payment_screenshot(req_id: int, admin: dict = Depends(require_admin)):
    with db() as conn:
        req = paylib.get_request(conn, req_id)
    if not req or not req.get("screenshot_path"):
        raise HTTPException(status_code=404, detail="No screenshot for this request.")
    path = req["screenshot_path"]
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Screenshot file is missing.")
    ext = os.path.splitext(path)[1].lower()
    media = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
             ".webp": "image/webp"}.get(ext, "application/octet-stream")
    with open(path, "rb") as f:
        return Response(content=f.read(), media_type=media)


@app.post("/api/admin/payments/{req_id}/approve")
def admin_payment_approve(req_id: int, body: ApprovePaymentRequest,
                          admin: dict = Depends(require_admin)):
    with db() as conn:
        try:
            result = paylib.approve(conn, req_id, admin["id"], body.premium_days, body.note)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    return {"status": "approved", **result}


@app.post("/api/admin/payments/{req_id}/reject")
def admin_payment_reject(req_id: int, body: RejectPaymentRequest,
                         admin: dict = Depends(require_admin)):
    with db() as conn:
        try:
            result = paylib.reject(conn, req_id, admin["id"], body.reason)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    return {"status": "rejected", **result}


@app.post("/api/admin/unlock-profile/{user_id}")
def admin_unlock_profile(user_id: int, admin: dict = Depends(require_user)):
    if admin.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin role required (profile-lock override).")
    with db() as conn:
        conn.execute("UPDATE student_profiles SET locked=0, locked_fields=NULL WHERE user_id=?", (user_id,))
    return {"status": "unlocked", "user_id": user_id}


@app.get("/api/profile")
def get_profile(user: dict = Depends(require_user)):
    with db() as conn:
        return {"profile": authlib.load_profile(conn, user["id"])}


# ---------------------------------------------------------------------------
# MODULE 4-8 — analysis + eligibility
# ---------------------------------------------------------------------------
@app.post("/api/analyze", dependencies=[Depends(rate_limiter("prediction"))])
def analyze(profile: StudentProfile, authorization: str | None = Header(None)):
    user = current_user(authorization)
    plan = planlib.effective_plan(user)
    cap = planlib.caps(plan)
    result = run_analysis(profile)

    total = len(result["matches"])
    # ---- feature gating ----
    if cap["result_limit"] is not None:
        result["matches"] = result["matches"][: cap["result_limit"]]
    if not cap["historical_cutoffs"]:
        for m in result["matches"]:
            m["history"] = {}            # historical cutoffs are a premium feature
    result["plan"] = plan
    result["capabilities"] = cap
    result["total_matches"] = total
    result["returned_matches"] = len(result["matches"])
    result["limited"] = cap["result_limit"] is not None and total > cap["result_limit"]
    result["locked_features"] = planlib.locked_features(plan)

    with db() as conn:
        planlib.log_usage(conn, user["id"] if user else None, plan, "prediction", profile.admission_type)
        if user and plan == "premium":
            planlib.lock_profile_scores(conn, user["id"])   # lock score after a paid prediction
    return {"profile": profile.model_dump(), **result}


@app.post("/api/eligibility")
def eligibility(profile: StudentProfile):
    return {"eligibility": eligibility_for(profile)}


# ---------------------------------------------------------------------------
# MODULE 10 / 11 — reports
# ---------------------------------------------------------------------------
@app.post("/api/report/excel", dependencies=[Depends(rate_limiter("excel_export"))])
def report_excel(profile: StudentProfile, authorization: str | None = Header(None)):
    user = current_user(authorization)
    plan = planlib.effective_plan(user)
    if not planlib.caps(plan)["excel_export"]:
        raise HTTPException(status_code=403, detail="Excel export is a Premium feature. Upgrade to download reports.")
    result = run_analysis(profile)
    with db() as conn:
        planlib.log_usage(conn, user["id"] if user else None, plan, "excel_export", profile.admission_type)
    data = build_excel(profile.model_dump(), result)
    return Response(content=data,
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": "attachment; filename=CAP_Admission_Report.xlsx"})


@app.post("/api/report/pdf", dependencies=[Depends(rate_limiter("pdf_export"))])
def report_pdf(profile: StudentProfile, authorization: str | None = Header(None)):
    user = current_user(authorization)
    plan = planlib.effective_plan(user)
    if not planlib.caps(plan)["pdf_export"]:
        raise HTTPException(status_code=403, detail="PDF export is a Premium feature. Upgrade to download reports.")
    result = run_analysis(profile)
    with db() as conn:
        planlib.log_usage(conn, user["id"] if user else None, plan, "pdf_export", profile.admission_type)
    data = build_pdf(profile.model_dump(), result)
    return Response(content=data, media_type="application/pdf",
                    headers={"Content-Disposition": "attachment; filename=CAP_Admission_Report.pdf"})

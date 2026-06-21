# CAP Admission Platform — Public Beta Deployment Guide

End-to-end deployment for the public beta.

```
 Browser ──▶ Vercel (Next.js frontend)  ──/api/* rewrite──▶  Railway (FastAPI backend)
                                                                 └── persistent volume: cap.db + payment screenshots + backups
```

- **Frontend → Vercel** (root dir `frontend/`)
- **Backend → Railway** (root dir `backend/`) — Render is a documented fallback (`render.yaml`)
- **Database → SQLite** (`cap.db`) on a Railway **persistent volume** (retained for beta)

> The browser only ever talks to the Vercel domain. Next.js rewrites `/api/*` to the
> backend **server-side**, so there is no browser CORS for normal use.

---

## 0. Prerequisites (accounts & secrets you must provide)

| # | What | Why |
|---|------|-----|
| A | **GitHub account** + a new empty repo | Vercel & Railway deploy from GitHub |
| B | **Railway account** (railway.app) | hosts the backend + volume |
| C | **Vercel account** (vercel.com) | hosts the frontend |
| D | **SMTP credentials** (Gmail app password / SendGrid / Mailgun…) | sends email-verification + password-reset emails |
| E | **UPI ID + payee name** (your Google Pay / merchant VPA) | shown on the Premium payment page |
| F | A copy of the real **`cap.db`** (49 MB, already on this machine at `backend/cap.db`) | the 106k-row production dataset (not in git) |

---

## 1. Push the code to GitHub  *(you must do this — needs your GitHub login)*

The repo is already initialised locally with a clean first commit (no secrets, no `cap.db`).

```bash
# from the project root
gh auth login                       # if not already authenticated
gh repo create cap-admission-platform --private --source=. --remote=origin --push
# OR, with an existing empty repo:
#   git remote add origin https://github.com/<you>/cap-admission-platform.git
#   git push -u origin main
```

**Verify:** the repo appears on GitHub and **does not** contain `cap.db`, `.env`, or `node_modules`.

---

## 2. Deploy the backend to Railway  *(needs your Railway login)*

1. **New Project → Deploy from GitHub repo →** select the repo.
2. Service **Settings → Root Directory = `backend`**. (Nixpacks auto-detects Python via `runtime.txt`; start command comes from `railway.json`.)
3. **Add a Volume** (Service → Variables/Volumes → New Volume), mount path **`/data`**.
4. **Variables** — paste from `backend/.env.production.example` and fill real values:
   ```
   CAP_ENV=production
   CAP_ALLOWED_ORIGINS=https://<your-vercel-domain>     # fill after step 3 (use a placeholder first)
   CAP_APP_BASE_URL=https://<your-vercel-domain>
   CAP_TRUST_PROXY=1
   CAP_DB_PATH=/data/cap.db
   CAP_PAYMENTS_DIR=/data/payments
   CAP_BACKUP_DIR=/data/backups
   CAP_EMAIL_MODE=smtp
   CAP_EMAIL_FROM=no-reply@<yourdomain>
   CAP_SMTP_HOST=...  CAP_SMTP_PORT=587  CAP_SMTP_USER=...  CAP_SMTP_PASSWORD=...  CAP_SMTP_STARTTLS=1
   CAP_UPI_ID=<your-vpa>  CAP_PAYEE_NAME=CAP Admission Platform
   CAP_PREMIUM_PRICE=199  CAP_PREMIUM_DAYS=30  CAP_MAX_SCREENSHOT_KB=4096
   ```
   > The app **refuses to start** in production if `CAP_ALLOWED_ORIGINS` is empty/`*`, or if a dev-only flag is on. That is intentional.
5. Deploy. Railway gives a public URL like `https://cap-backend-production.up.railway.app`.

6. **Upload the real database to the volume** (the empty volume otherwise yields zero predictions). Easiest path — Railway CLI:
   ```bash
   npm i -g @railway/cli && railway login
   railway link                 # pick the project/service
   # copy the local cap.db into the running container's volume:
   railway run bash -c "cat > /data/cap.db" < backend/cap.db
   # then restart the service so it picks up the populated DB
   ```
   (Alternative: a one-off `railway shell` + `curl`/upload, or a temporary admin ingest. The CLI pipe above is simplest.)

**Verify:**
```bash
curl https://<railway-url>/api/health           # -> {"status":"ok"}
curl https://<railway-url>/api/stats             # -> cutoffs: 106847, institutes: 714, ...
```

---

## 3. Deploy the frontend to Vercel  *(needs your Vercel login)*

1. **Add New → Project →** import the same GitHub repo.
2. **Root Directory = `frontend`** (Vercel auto-detects Next.js).
3. **Environment Variable:**
   ```
   NEXT_PUBLIC_API_URL = https://<your-railway-url>
   ```
   (Inlined at build time — must be set **before** the first build.)
4. Deploy. Vercel gives `https://<your-app>.vercel.app`.

**Verify:** open the URL — the app loads, header shows **API Online**, and the Student Profile dropdowns populate (proof the `/api/*` rewrite reaches Railway).

---

## 4. Cross-wire the origins  *(closes CORS / link correctness)*

Back in **Railway**, set the real Vercel domain and redeploy:
```
CAP_ALLOWED_ORIGINS=https://<your-app>.vercel.app
CAP_APP_BASE_URL=https://<your-app>.vercel.app
```
**Verify:** `curl https://<railway-url>/api/health` still ok after redeploy.

---

## 5. Provision an admin  *(needs Railway shell)*

```bash
railway run python -m app.make_admin you@youremail.com     # after you've registered that account in the UI
```
**Verify:** log in as that user → the **Admin** tab loads the dataset + payment-review panels (403 means the role didn't take — re-login).

---

## 6. Production smoke test (end-to-end)

| Step | Expected |
|------|----------|
| Register a new account | account created; a **real** verification email arrives (proves SMTP) |
| Click the email link | banner clears; email verified |
| Fill profile → Analyze | predictions render (Free = top-10) |
| Upgrade → pay UPI → submit UTR | "Payment under review" |
| Admin → Payment Review Queue → Approve | user becomes **Premium**, expiry set |
| Forgot password → reset link → new password | reset email arrives; new password works |

---

## 7. Database backup & restore strategy

SQLite lives on the Railway volume at `/data/cap.db`. Backups use the **online backup API** (consistent under WAL — not a raw copy).

- **Manual / scheduled backup:**
  ```bash
  railway run python scripts/backup_db.py      # writes /data/backups/cap_<ts>.db, keeps last 14
  ```
  Schedule daily via a **Railway Cron** service (or Render Cron Job) running that command.
- **Pull a backup off-platform** (recommended weekly):
  ```bash
  railway run bash -c "cat /data/backups/$(ls -t /data/backups | head -1)" > cap_backup.db
  ```
- **Restore** (stop the service first):
  ```bash
  railway run python scripts/restore_db.py --latest      # or pass a specific backup path
  ```
  The current DB is snapshotted to `pre_restore_*.db` before overwrite, and integrity is checked.

---

## 8. Rollback

- **Frontend:** Vercel → Deployments → promote the previous deployment.
- **Backend:** Railway → Deployments → redeploy the previous build.
- **Data:** `scripts/restore_db.py` from the latest good backup.

---

## 9. Known beta constraints (by design, documented)

- **Single worker / single replica** — the in-process rate limiter is per-worker and SQLite is single-writer. Do not scale `numReplicas` > 1 without moving to Postgres + a shared rate-limit store.
- **Payment screenshots** capped at ~4 MB (`CAP_MAX_SCREENSHOT_KB=4096`) to stay under Vercel's proxy body limit.
- **SQLite on a volume** is right for beta; plan the Postgres migration before high concurrency.
- **Email is required** for verification + reset — without SMTP those flows don't deliver.

---

## Files added for deployment

| File | Purpose |
|------|---------|
| `backend/Procfile`, `backend/railway.json` | backend start command + healthcheck (Railway) |
| `backend/runtime.txt`, `backend/.python-version` | pin Python 3.12 |
| `render.yaml` | Render fallback (service + disk + env) |
| `backend/.env.production.example` | backend production env template |
| `backend/scripts/backup_db.py`, `restore_db.py` | consistent backup/restore |
| `frontend/vercel.json` | Vercel build config |
| `frontend/.env.production.example` | frontend production env template |

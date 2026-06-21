# One-shot launcher for the CAP Admission Intelligence Platform (Windows).
# Starts the FastAPI backend (8000) and the Next.js frontend (3020).
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot

Write-Host "Installing backend deps..." -ForegroundColor Cyan
py -m pip install -r "$root\backend\requirements.txt" | Out-Null

Write-Host "Seeding sample database..." -ForegroundColor Cyan
Push-Location "$root\backend"; py -m app.seed; Pop-Location

Write-Host "Starting backend on http://127.0.0.1:8000 ..." -ForegroundColor Green
Start-Process -FilePath "py" -ArgumentList "-m","uvicorn","main:app","--port","8000" -WorkingDirectory "$root\backend"

Write-Host "Installing frontend deps (first run only)..." -ForegroundColor Cyan
if (-not (Test-Path "$root\frontend\node_modules")) { Push-Location "$root\frontend"; npm install; Pop-Location }

Write-Host "Starting frontend on http://localhost:3020 ..." -ForegroundColor Green
Push-Location "$root\frontend"; npm run dev

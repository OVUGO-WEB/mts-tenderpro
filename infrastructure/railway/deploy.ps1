#!/usr/bin/env pwsh
# === MTS TenderPro AI — Railway Deployment Script ===
# Run: infrastructure\railway\deploy.ps1
# Prereq: railway CLI authenticated (railway login)

$ErrorActionPreference = "Stop"
$RAILWAY_BIN = "$env:APPDATA\npm\node_modules\@railway\cli\bin\railway.exe"

if (!(Test-Path $RAILWAY_BIN)) {
    Write-Host "ERROR: Railway CLI not found. Run: npm install -g @railway/cli --foreground-scripts" -ForegroundColor Red
    exit 1
}

# Verify auth
Write-Host "==> Checking Railway auth..." -ForegroundColor Cyan
& $RAILWAY_BIN whoami 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: Not authenticated. Run: railway login" -ForegroundColor Red
    exit 1
}

# --- Step 1: Create Project (if not linked) ---
Write-Host "==> Checking project link..." -ForegroundColor Cyan
$statusOutput = & $RAILWAY_BIN status 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Host "==> Creating new Railway project..." -ForegroundColor Cyan
    & $RAILWAY_BIN init
}

# --- Step 2: Add PostgreSQL ---
Write-Host "==> Adding PostgreSQL..." -ForegroundColor Cyan
& $RAILWAY_BIN add --plugin postgres 2>&1

# --- Step 3: Add Redis ---
Write-Host "==> Adding Redis..." -ForegroundColor Cyan
& $RAILWAY_BIN add --plugin redis 2>&1

# --- Step 4: Deploy API Service ---
Write-Host "==> Deploying API service..." -ForegroundColor Cyan
Set-Location "$PSScriptRoot\..\..\.."
& $RAILWAY_BIN service create tenderpro-api 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Host "Service may already exist, continuing..." -ForegroundColor Yellow
}

# Set API env vars
Write-Host "==> Configuring API environment variables..." -ForegroundColor Cyan
& $RAILWAY_BIN variables --service tenderpro-api --set "APP_ENV=production"
& $RAILWAY_BIN variables --service tenderpro-api --set "APP_DEBUG=false"
& $RAILWAY_BIN variables --service tenderpro-api --set "STORAGE_PROVIDER=local"
& $RAILWAY_BIN variables --service tenderpro-api --set "AI_PROVIDER=mock"
& $RAILWAY_BIN variables --service tenderpro-api --set "OCR_PROVIDER=mock"
& $RAILWAY_BIN variables --service tenderpro-api --set "TIMEZONE=Africa/Windhoek"
& $RAILWAY_BIN variables --service tenderpro-api --set "CURRENCY=NAD"

# --- Step 5: Deploy Web Service ---
Write-Host "==> Deploying Web service..." -ForegroundColor Cyan
& $RAILWAY_BIN service create tenderpro-web 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Host "Service may already exist, continuing..." -ForegroundColor Yellow
}

& $RAILWAY_BIN variables --service tenderpro-web --set "WEB_PORT=80"

# --- Step 6: Trigger Deploy ---
Write-Host "==> Triggering deployment..." -ForegroundColor Cyan
& $RAILWAY_BIN up --service tenderpro-api 2>&1

Write-Host ""
Write-Host "=== Deployment initiated ===" -ForegroundColor Green
Write-Host ""
Write-Host "NEXT STEPS:" -ForegroundColor Yellow
Write-Host "1. Set secrets in Railway dashboard (SECRET_KEY, JWT_SECRET, ENCRYPTION_KEY)"
Write-Host "2. Run migrations: railway run --service tenderpro-api 'alembic upgrade head'"
Write-Host "3. Seed DB: railway run --service tenderpro-api 'python -m app.seeds.seed'"
Write-Host "4. Add custom domain (tenderpro.com.na) in Railway dashboard"
Write-Host ""
Write-Host "Check status: railway status"
Write-Host "View logs: railway logs --service tenderpro-api"

#!/usr/bin/env bash
# MTS TenderPro AI — Cloudflare Deployment Script
# Deploys backend (Containers) + frontend (Pages) + supporting services
set -euo pipefail

echo "╔══════════════════════════════════════════════════════════╗"
echo "║  MTS TenderPro AI — Cloudflare Deployment              ║"
echo "╚══════════════════════════════════════════════════════════╝"

# ── Configuration (override via environment variables) ──
ACCOUNT_ID="${CF_ACCOUNT_ID:?ERROR: CF_ACCOUNT_ID must be set}"
API_APP_NAME="${CF_API_APP_NAME:-mts-tenderpro-api}"
WEB_APP_NAME="${CF_WEB_APP_NAME:-mts-tenderpro-web}"
R2_BUCKET="${CF_R2_BUCKET:-tenderpro-documents}"
REGION="${CF_REGION:-auto}"

# ── Step 1: Create R2 Bucket (if not exists) ──
echo ""
echo "📦 Step 1: Setting up R2 bucket..."
if wrangler r2 bucket get "$R2_BUCKET" 2>/dev/null; then
  echo "  ✓ R2 bucket '$R2_BUCKET' already exists"
else
  wrangler r2 bucket create "$R2_BUCKET" --location="$REGION"
  echo "  ✓ R2 bucket '$R2_BUCKET' created"
fi

# ── Step 2: Create KV Namespace (if not exists) ──
echo ""
echo "🗄️  Step 2: Setting up KV namespace..."
KV_RESULT=$(wrangler kv:namespace create "TENDERPRO_CACHE" 2>&1 || true)
if echo "$KV_RESULT" | grep -q "already exists"; then
  echo "  ✓ KV namespace already exists"
  # Extract existing ID
  KV_ID=$(wrangler kv:namespace list 2>/dev/null | grep -o '"id": "[^"]*"' | head -1 | cut -d'"' -f4)
else
  KV_ID=$(echo "$KV_RESULT" | grep -o '"id": "[^"]*"' | head -1 | cut -d'"' -f4)
  echo "  ✓ KV namespace created (ID: $KV_ID)"
fi

# ── Step 3: Set Secrets ──
echo ""
echo "🔐 Step 3: Setting secrets..."
echo "  Setting SECRET_KEY..."
openssl rand -hex 32 | wrangler secret put SECRET_KEY --app="$API_APP_NAME"

echo "  Setting JWT_SECRET..."
openssl rand -hex 32 | wrangler secret put JWT_SECRET --app="$API_APP_NAME"

echo "  Setting ENCRYPTION_KEY..."
openssl rand -hex 32 | wrangler secret put ENCRYPTION_KEY --app="$API_APP_NAME"

echo "  Setting DATABASE_URL..."
read -sp "  Enter DATABASE_URL (PostgreSQL connection string): " DB_URL
echo ""
echo "$DB_URL" | wrangler secret put DATABASE_URL --app="$API_APP_NAME"

echo "  Setting REDIS_URL..."
read -sp "  Enter REDIS_URL (optional, press Enter to skip): " REDIS_URL
echo ""
if [ -n "$REDIS_URL" ]; then
  echo "$REDIS_URL" | wrangler secret put REDIS_URL --app="$API_APP_NAME"
fi

echo "  Setting S3 credentials for R2..."
echo "  R2 Access Key ID:"
read -r R2_ACCESS
echo "$R2_ACCESS" | wrangler secret put S3_ACCESS_KEY --app="$API_APP_NAME"
echo "  R2 Secret Access Key:"
read -rsp "  " R2_SECRET
echo ""
echo "$R2_SECRET" | wrangler secret put S3_SECRET_KEY --app="$API_APP_NAME"

# ── Step 4: Deploy Backend (Containers) ──
echo ""
echo "🚀 Step 4: Deploying backend to Cloudflare Containers..."
cd "$(dirname "$0")/../../.."
wrangler deploy --config=wrangler.toml --app="$API_APP_NAME"

# ── Step 5: Deploy Frontend (Pages) ──
echo ""
echo "🌐 Step 5: Deploying frontend to Cloudflare Pages..."
cd apps/web
npx wrangler pages deploy dist --project-name="$WEB_APP_NAME" --branch=main

# ── Step 6: Verify ──
echo ""
echo "✅ Step 6: Verification..."
echo "  Checking backend health..."
sleep 5
BACKEND_URL="https://$API_APP_NAME.$ACCOUNT_ID.workers.dev"
curl -sf "$BACKEND_URL/health" && echo "  ✓ Backend healthy" || echo "  ✗ Backend not responding (may need a moment)"

echo ""
echo "╔══════════════════════════════════════════════════════════╗"
echo "║  Deployment Complete!                                    ║"
echo "╠══════════════════════════════════════════════════════════╣"
echo "║  Backend: $BACKEND_URL"
echo "║  Frontend: https://$WEB_APP_NAME.pages.dev"
echo "╚══════════════════════════════════════════════════════════╝"

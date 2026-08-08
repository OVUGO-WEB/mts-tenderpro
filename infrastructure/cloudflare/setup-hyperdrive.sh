#!/usr/bin/env bash
# MTS TenderPro AI — Cloudflare Hyperdrive Setup
# Creates a Hyperdrive config for PostgreSQL connection pooling + caching
set -euo pipefail

echo "╔══════════════════════════════════════════════════════════╗"
echo "║  MTS TenderPro AI — Hyperdrive Setup                   ║"
echo "╚══════════════════════════════════════════════════════════╝"

# ── Get PostgreSQL connection details ──
echo ""
echo "📊 PostgreSQL Connection Details"
read -rp "  Host: " PG_HOST
read -rp "  Port [5432]: " PG_PORT
PG_PORT=${PG_PORT:-5432}
read -rp "  Database: " PG_DB
read -rp "  Username: " PG_USER
read -rsp "  Password: " PG_PASS
echo ""

# Build connection string
PG_URL="postgresql://${PG_USER}:${PG_PASS}@${PG_HOST}:${PG_PORT}/${PG_DB}"

# ── Create Hyperdrive config ──
echo ""
echo "⚡ Creating Hyperdrive config..."
wrangler hyperdrive create tenderpro-db \
  --connection-string="$PG_URL" \
  --max-capacity=60 \
  --max-idle=10

echo ""
echo "✓ Hyperdrive config created!"
echo ""
echo "Next steps:"
echo "  1. Run: wrangler hyperdrive list"
echo "  2. Copy the config ID"
echo "  3. Add to wrangler.toml:"
echo ""
echo "     [[hyperdrive]]"
echo "     binding = \"HYPERDRIVE\""
echo "     id = \"<your-config-id>\""
echo ""
echo "  4. Redeploy: wrangler deploy"

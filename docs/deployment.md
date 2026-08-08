# MTS TenderPro AI — Deployment Guide

> This guide covers two deployment targets:
> - **Cloudflare** (recommended for production) — Containers + Pages + R2
> - **Docker** (local/self-hosted) — Docker Compose on any VPS

---

# Part A: Cloudflare Deployment (Recommended)

> **Platform:** Cloudflare (Containers + Pages + R2 + Hyperdrive + KV)
> **Strategy:** Zero code rewrites — existing FastAPI + React stack runs as-is
> **Cost:** ~$5-15/month for typical usage (Containers + external Postgres)

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        Cloudflare Edge                           │
│                                                                  │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────────┐  │
│  │   Pages      │    │  Containers  │    │   Hyperdrive     │  │
│  │  (React UI)  │───▶│  (FastAPI)   │───▶│  (PG Pooling)   │  │
│  └──────────────┘    └──────────────┘    └──────────────────┘  │
│        │                    │                       │           │
│        │              ┌─────┴─────┐                 │           │
│        │              │    R2     │                 │           │
│        │              │ (Storage) │                 │           │
│        │              └───────────┘                 │           │
│        │                                            │           │
└────────┼────────────────────────────────────────────┼───────────┘
         │                                            │
         ▼                                            ▼
   tenderpro-web.pages.dev                    External PostgreSQL
   (Frontend URL)                             (Neon/Supabase/Render)
```

## Prerequisites

| Tool | Install | Purpose |
|------|---------|---------|
| Node.js 20+ | `nvm install 20` | Wrangler + build |
| Wrangler CLI | `npm i -g wrangler` | Cloudflare management |
| Python 3.11+ | system | Local API testing |
| PostgreSQL | Neon/Supabase/etc. | External database |

## Quick Deploy (5 minutes)

### 1. Clone & Install

```bash
git clone https://github.com/<your-repo>/mts-tenderpro.git
cd mts-tenderpro
npm install --prefix apps/web
pip install -r apps/api/requirements.txt
```

### 2. Authenticate with Cloudflare

```bash
wrangler login
# Verify:
wrangler whoami
```

### 3. Create Cloudflare Resources

```bash
# R2 bucket for document storage
wrangler r2 bucket create tenderpro-documents --location=auto

# KV namespace for caching
wrangler kv:namespace create TENDERPRO_CACHE
# → Copy the ID, paste into wrangler.toml [[kv_namespaces]]
```

### 4. Set Secrets

```bash
# Generate secrets
export SECRET_KEY=$(openssl rand -hex 32)
export JWT_SECRET=$(openssl rand -hex 32)
export ENCRYPTION_KEY=$(openssl rand -hex 32)

# Set as Cloudflare secrets
echo "$SECRET_KEY" | wrangler secret put SECRET_KEY
echo "$JWT_SECRET" | wrangler secret put JWT_SECRET
echo "$ENCRYPTION_KEY" | wrangler secret put ENCRYPTION_KEY

# Database (Neon/Supabase/etc.)
echo "postgresql+psycopg2://user:pass@host:5432/tenderpro" | wrangler secret put DATABASE_URL

# R2 credentials (get from Cloudflare dashboard → R2 → Manage API Tokens)
echo "your-r2-access-key" | wrangler secret put S3_ACCESS_KEY
echo "your-r2-secret-key" | wrangler secret put S3_SECRET_KEY
```

### 5. Migrate Database

```bash
export DATABASE_URL=postgresql+psycopg2://user:pass@host:5432/tenderpro
cd apps/api
alembic upgrade head
cd ../..
```

### 6. Deploy

```bash
# Backend (Containers)
wrangler deploy --config=wrangler.toml

# Frontend (Pages)
cd apps/web
npm run build
npx wrangler pages deploy dist --project-name=mts-tenderpro-web
```

## Service Configuration

### Backend — Cloudflare Containers

**File:** `wrangler.toml`

Containers run our existing FastAPI Docker image on Cloudflare's edge:

| Resource | Limit | Notes |
|----------|-------|-------|
| CPU | 1 vCPU/instance | Scales with demand |
| Memory | 2 GiB/instance | Sufficient for FastAPI + OCR |
| Instances | 1-3 | Auto-scaling |
| Timeout | 60s | Configurable |

### Frontend — Cloudflare Pages

**File:** `apps/web/wrangler.toml`

| Setting | Value |
|---------|-------|
| Build | `npm run build` |
| Output | `dist` |
| SPA | Yes (`_redirects` handles routing) |
| CDN | Global (automatic) |
| SSL | Automatic (Let's Encrypt) |

### Database — External PostgreSQL + Hyperdrive

**Recommended providers:**

| Provider | Free Tier | Region | Best For |
|----------|-----------|--------|----------|
| Neon | 512 MB | EU/US | Serverless PG, scales to zero |
| Supabase | 500 MB | EU/US | Full backend-as-a-service |
| Render | 1 GB | EU | Simple managed PG |
| Railway | $5 credit | EU/US | Easy setup |

**Setup Hyperdrive (connection pooling):**

```bash
wrangler hyperdrive create tenderpro-db \
  --connection-string="postgresql://user:pass@host:5432/tenderpro" \
  --max-capacity=60
```

Then add the ID to `wrangler.toml`:
```toml
[[hyperdrive]]
binding = "HYPERDRIVE"
id = "<your-hyperdrive-id>"
```

### Storage — Cloudflare R2

R2 is S3-compatible. Our existing boto3 integration works without code changes.

| Feature | Value |
|---------|-------|
| Cost | $0.015/GB/mo |
| Egress | **Free** (unlike S3) |
| Endpoint | `https://<account-id>.r2.cloudflarestorage.com` |
| Bucket | `tenderpro-documents` |

### Cache — Cloudflare KV

| Use Case | TTL |
|----------|-----|
| Session tokens | 24h |
| API response cache | 5m |
| Price memory | 1h |

## Environment Variables

### Required Secrets

| Variable | How to Generate | Purpose |
|----------|----------------|---------|
| `SECRET_KEY` | `openssl rand -hex 32` | App encryption |
| `JWT_SECRET` | `openssl rand -hex 32` | JWT signing |
| `ENCRYPTION_KEY` | `openssl rand -hex 32` | Fernet encryption |
| `DATABASE_URL` | From PG provider | Database connection |
| `S3_ACCESS_KEY` | R2 dashboard | R2 access |
| `S3_SECRET_KEY` | R2 dashboard | R2 access |

### Optional Secrets

| Variable | Purpose |
|----------|---------|
| `REDIS_URL` | Queue/session cache (Upstash recommended) |
| `OPENAI_API_KEY` | Real AI provider |
| `ANTHROPIC_API_KEY` | Alternative AI |
| `SMTP_PASSWORD` | Email sending (Resend recommended) |
| `SENTRY_DSN` | Error tracking |

## Custom Domain

### 1. Add domain to Cloudflare

Dashboard → Websites → Add site → tenderpro.com.na

### 2. Configure DNS

```
CNAME  api  →  mts-tenderpro-api.<account>.workers.dev
CNAME  www  →  mts-tenderpro-web.pages.dev
```

### 3. Update wrangler.toml

```toml
routes = [
  { pattern = "api.tenderpro.com.na", custom_domain = true },
]
```

### 4. Update CORS

```bash
echo "https://tenderpro.com.na,https://www.tenderpro.com.na" | wrangler secret put CORS_ORIGINS
```

## Monitoring & Operations

### Health Checks

```bash
curl https://mts-tenderpro-api.<account>.workers.dev/health
curl https://mts-tenderpro-api.<account>.workers.dev/metrics
```

### Logs

```bash
# Real-time logs
wrangler tail --config=wrangler.toml

# Filter by status
wrangler tail --format=pretty --status=error
```

### Scaling Adjustment

Edit `wrangler.toml`:
```toml
[[containers.scaling]]
min_instances = 1     # Always-on (no cold start)
max_instances = 5     # Peak load
```

## Cost Estimate

| Service | Monthly | Notes |
|---------|---------|-------|
| Containers | ~$5 | 1 instance avg |
| Pages | Free | Static hosting |
| R2 | ~$0.10 | <10 GB |
| Hyperdrive | Free | Included with Containers |
| Workers | Free | <100k req/day |
| External PG | $0-10 | Neon free tier |
| **Total** | **~$5-15** | |

## Rollback

```bash
# View deployments
wrangler deployments list --config=wrangler.toml

# Rollback to previous
wrangler rollback <deployment-id> --config=wrangler.toml
```

---

# Part B: Docker Deployment (Self-Hosted)

> For users who prefer to run on their own VPS or local machine.

## Prerequisites

- Docker 24+ and Docker Compose v2
- 4GB RAM minimum (8GB recommended)
- 10GB free disk space

## Quick Start

```bash
# 1. Clone and configure
git clone <repo-url> mts-tenderpro
cd mts-tenderpro
cp .env.example .env

# 2. Start all services
docker compose up -d

# 3. Access
# Web:    http://localhost:5173
# API:    http://localhost:8000
# Docs:   http://localhost:8000/docs
```

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `sqlite:///./tenderpro.db` | DB connection (SQLite for dev, PostgreSQL for prod) |
| `POSTGRES_PASSWORD` | `tenderpro_dev_password` | PostgreSQL password (change in production!) |
| `JWT_SECRET` | `dev-jwt-secret...` | JWT signing key (generate new for production) |
| `ENCRYPTION_KEY` | `dev-encryption-key...` | Fernet key for banking/backup encryption |
| `AI_PROVIDER` | `mock` | AI backend: `mock`, `openai`, `anthropic` |
| `OCR_PROVIDER` | `mock` | OCR engine: `mock`, `tesseract` |
| `STORAGE_PROVIDER` | `local` | Storage: `local`, `s3`, `minio` |
| `PRICE_SEARCH_PROVIDER` | `mock` | Price memory: `mock`, `historical` |
| `SENTRY_DSN` | (empty) | Sentry error tracking DSN |
| `CORS_ORIGINS` | `http://localhost:5173,...` | Allowed CORS origins |

## Production Deployment

### Database (PostgreSQL)

```bash
# Set in .env:
DATABASE_URL=postgresql+psycopg2://tenderpro:<password>@postgres:5432/tenderpro
POSTGRES_PASSWORD=<strong-password>
```

### Backups

```bash
# Manual backup
./infrastructure/scripts/backup.sh full

# Automated (cron)
0 2 * * * /opt/tenderpro/infrastructure/scripts/backup.sh full
0 3 * * * /opt/tenderpro/infrastructure/scripts/backup.sh cleanup
```

### SSL/TLS

Use a reverse proxy (nginx/traefik) with Let's Encrypt.

## Health Checks

- `GET /health` — Basic health (DB, Redis, Storage)
- `GET /ready` — Readiness probe
- `GET /api/v1/health/detailed` — Extended with metrics

## Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| `503` on startup | DB not ready | Wait for postgres healthcheck |
| OCR fails | Tesseract not installed | `apt install tesseract-ocr` or use mock |
| Rate limited (429) | Too many requests | Increase `RATE_LIMIT_PER_MINUTE` |
| Container won't start (CF) | Check `wrangler tail` for errors |
| Database connection fail (CF) | Verify DATABASE_URL + Hyperdrive config |
| CORS errors (CF) | Update CORS_ORIGINS secret |
| R2 upload fails (CF) | Verify S3_ACCESS_KEY + S3_SECRET_KEY |
| Cold start slow (CF) | Set `min_instances = 1` |

---

*Last updated: 2026-08-08 — Cloudflare deployment scaffold added*

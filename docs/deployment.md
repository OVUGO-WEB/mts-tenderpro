# MTS TenderPro AI — Deployment Guide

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

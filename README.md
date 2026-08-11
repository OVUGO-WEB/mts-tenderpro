# MTS TenderPro AI — Personal Edition

Namibia-Only AI Tender Intelligence, Pricing & Bid Management Platform.

**Scope:** Namibia (NAD, Africa/Windhoek) | **Type:** Private internal tool

## Overview

MTS TenderPro AI takes a tender from *"I just received this document"* to *"I know whether we should bid, which company should bid, what it requires, what's missing, what every BoQ item costs, which suppliers to contact, expected margin, risks, and if the bid package is ready."*

**Lifecycle:** DISCOVER → CAPTURE → READ → UNDERSTAND → QUALIFY → PRICE → SOURCE → COMPLY → PREPARE → REVIEW → SUBMIT → TRACK → LEARN

## Architecture

```
apps/api      — FastAPI + SQLAlchemy + Alembic + Pydantic (Python 3.12+)
apps/web      — React 18 + TypeScript + Vite + Tailwind + TanStack Query
apps/mobile   — Flutter offline-first (scaffold)
docs/         — Master specs (source of truth)
```

## Quick Start

### Prerequisites
- Python 3.12+
- Node.js 20+
- PostgreSQL 16+ (or SQLite for dev)

### Backend

```bash
cd apps/api
pip install -r requirements.txt

# Configure
cp .env.example .env
# Edit .env — set ENCRYPTION_KEY, DATABASE_URL, JWT_SECRET

# Generate encryption key:
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

# Run migrations
alembic upgrade head

# Start
uvicorn app.main:app --reload --port 8000
```

### Frontend

```bash
cd apps/web
npm install
npm run dev
```

### Seed (first run)

The API auto-seeds an admin user on startup. Check logs for the temporary password (must be changed on first login).

## API Documentation

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc
- Health: http://localhost:8000/health
- Metrics: http://localhost:8000/metrics

## Key Features

| Module | Description |
|--------|-------------|
| **Discovery** | Automated tender discovery from 12 Namibian sources |
| **OCR** | Document processing with Tesseract (mock fallback) |
| **Compliance** | 7 Namibian requirement types with expiry tracking |
| **BoQ** | Spreadsheet-style bill of quantities with pricing |
| **Pricing** | Landed cost, margin, VAT calculations |
| **Suppliers** | RFQ packages (XLSX), quote comparison |
| **Risk** | 4-dimension risk scoring (compliance/pricing/delivery/commercial) |
| **Bid/No-Bid** | AI-powered decision engine with reasoning |
| **Submission** | 11-section bid builder with final audit |
| **Analytics** | Win rate, pipeline, margin analysis |
| **AI Assistant** | 9-intent contextual assistant (DB-grounded) |

## Security

- JWT authentication (60min expiry)
- MFA/TOTP support
- Fernet encryption for banking data
- Rate limiting (60 req/min per IP)
- Account lockout after 5 failed attempts
- SQL injection prevention (parameterized queries + wildcard escaping)
- File upload validation (magic bytes + extension)
- RBAC (owner, tender_manager, finance, compliance, read_only)

## Testing

```bash
cd apps/api
python -m pytest tests/ -q
```

## Deployment

See `docs/deployment.md` for Railway deployment guide.

## License

Private — All rights reserved. Internal use only.

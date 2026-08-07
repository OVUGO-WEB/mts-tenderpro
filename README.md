# MTS TenderPro AI — Personal Edition

**Namibia-Only AI Tender Intelligence, Pricing & Bid Management Platform**

Private, evidence-driven tender operating system: **DISCOVER → CAPTURE → READ → UNDERSTAND → QUALIFY → PRICE → SOURCE → COMPLY → PREPARE → REVIEW → SUBMIT → TRACK → LEARN**

> **Core Principle:** Never guess when the source document, supplier, historical price, or user must provide the answer. Every AI result traceable to source. Human makes final commercial decision.

---

## Quick Start

### Prerequisites
- Docker & Docker Compose
- Node 20+ (for local web)
- Python 3.11+ (for local api)

### 1. Environment
```bash
cp .env.example .env
# edit .env — change SECRET_KEY, JWT_SECRET, POSTGRES_PASSWORD, ENCRYPTION_KEY
```

### 2. Run with Docker (recommended)
```bash
docker compose up --build
# api: http://localhost:8000  (docs: /docs, health: /health)
# web: http://localhost:5173
# postgres: localhost:5432
# redis: localhost:6379
```

### 3. Migrations & Seed
```bash
docker compose exec api alembic upgrade head
docker compose exec api python -m app.seeds.seed
# owner: admin@tenderpro.local / Admin123!
```

### 4. Local dev without Docker
```bash
# api
cd apps/api
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# web
cd apps/web
npm install
npm run dev
```

---

## Architecture

```
Flutter (mobile) + React Web (Vite/TS/Tailwind)
            ↓ REST /api/v1
        FastAPI (Python) — API + Worker
            ↓
   Postgres (core) | Redis (queue/cache) | S3/MinIO (docs)
            ↓
        AI Pipeline: OCR → Layout → Table → Extraction → RAG → LLM → Rules → Review
```

**Monorepo:**
```
apps/api       FastAPI, SQLAlchemy, Alembic, Pydantic, Redis Queue, S3 abstraction
apps/web       React, TypeScript, Vite, Tailwind, TanStack Query, Hook Form, Zod
packages/*     shared types/config/ui
database       migrations
infrastructure/docker
tests
docs           architecture, database, ai, deployment + MASTER SPEC & AUDIT
```

**Domains:** Identity & Access, Company Mgmt, Tender Discovery/Mgmt, Document Mgmt, OCR, Intelligence, Compliance, BOQ, Pricing, Suppliers, RFQs, Costing, Submission, Calendar, Notifications, Awards, Analytics, AI Assistant, Audit

---

## Key Features (Phased)

- **Phase 1 — Foundation:** Auth (JWT, RBAC, MFA-ready), multi-company profiles (encrypted banking), document storage (hash, MIME, version), audit logs, dashboard shell — **CURRENT**
- **Phase 2 — Tender Core:** Tender CRUD, 16-state workflow, source registry, calendar
- **Phase 3 — OCR & Intelligence:** Background pipeline, evidence model, addendum diff
- **Phase 4 — Compliance & Bid/No-Bid:** Matrix, expiry 90→0, matching, risk
- **Phase 5 — Pricing:** BOQ, price memory, waterfall, suppliers, RFQs, landed cost, VAT, margin vs markup
- **Phase 6 — Submission:** Auto-fill, builder, final audit, export
- **Phase 7 — Intelligence:** RAG, similarity, assistant
- **Phase 8 — Mobile & Offline:** Flutter, scanner, offline sync

---

## API

- `GET /health` — liveness
- `GET /ready` — DB + Redis + Storage
- `POST /api/v1/auth/login` — JWT
- `POST /api/v1/auth/register` — first owner bootstrap (disables after)
- `GET /api/v1/auth/me`
- `GET /api/v1/companies` | `POST /api/v1/companies` | `GET /api/v1/companies/{id}`
- `POST /api/v1/tenders` | `GET /api/v1/tenders` | `GET /api/v1/tenders/{id}`
- `POST /api/v1/tenders/{id}/documents` — upload

Docs: http://localhost:8000/docs

---

## Security

- Password hashing (bcrypt, 12 rounds), JWT (HS256, 24h), RBAC, CORS, rate limiting, input validation, file MIME/size validation, audit logging, encryption at rest for banking fields, secrets via .env only.

## Business Rules (enforced)

1. Never invent tender info / prices / suppliers
2. Never silently resolve conflicts — surface them
3. Never auto-submit — human approval mandatory
4. Never fabricate signatures
5. Deterministic math in code (VAT, totals, margin), never LLM arithmetic
6. Every AI field has evidence (document, page, confidence)
7. Every important change is audited

## Testing

```bash
# api
cd apps/api
pytest -q
pytest --cov=app

# web
cd apps/web
npm run typecheck
npm run lint
```

Critical tests: VAT, margin vs markup, BOQ totals, deadline calc, expiry, RBAC, company isolation, addendum diff.

## Docs

- `docs/MTS_TenderPro_MASTER_SPEC.md` — Master spec (63 sections)
- `docs/MTS_TenderPro_AUTONOMOUS_PROMPT.md` — Build prompt
- `docs/ARCHITECTURE_AUDIT_2026-08-07.md` — Audit + plan
- `docs/architecture.md` — (next)
- `docs/database.md`

---

**Status:** Phase 1 Foundation in progress — API + Web scaffolding live. See `docs/ARCHITECTURE_AUDIT_2026-08-07.md` for implementation plan.

**Namibia only. Private use. Evidence-driven. Audit-ready. NAD, Africa/Windhoek.**

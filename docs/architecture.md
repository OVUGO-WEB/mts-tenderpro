# MTS TenderPro AI — Architecture

**NAD | Africa/Windhoek | Namibia Only | Private Edition**

## Overview
Modular monolith — FastAPI + React + Postgres + Redis + S3 abstraction + AI Pipeline.

```
Web (React Vite) + Mobile (Flutter offline-first)
           ↓ REST /api/v1 + WS
        FastAPI (Pydantic, SQLAlchemy, Alembic, RBAC, Audit)
           ↓
  Postgres (core) | Redis (queue/cache) | S3/MinIO (docs)
           ↓
  AI Pipeline: OCR → Layout → Table → Extraction → Embeddings → Vector → RAG → LLM → Rules → Review
```

## Bounded Domains
Identity & Access, Company Mgmt, Tender Discovery/Mgmt, Document Mgmt, OCR, Tender Intelligence, Compliance, BOQ, Pricing, Suppliers, RFQs, Costing, Submission, Calendar, Notifications, Awards, Analytics, AI Assistant, Audit, Settings

## Provider Abstractions (replaceable)
- `AIProvider` (mock | openai | anthropic | gemini) — labelled `DEVELOPMENT PROVIDER` when mock
- `OCRProvider` (mock | tesseract | azure)
- `StorageProvider` (local | s3/minio)
- `TenderSourceProvider`, `PriceSearchProvider`, `SupplierCommunicationProvider`, `NotificationProvider`

Deterministic logic (VAT, BoQ totals, margin/markup, deadlines, expiry) is **code, not LLM**.

## Security
- Bcrypt 12 rounds, JWT HS256 24h, MFA-ready, RBAC (owner/tender_manager/finance/compliance/read_only), CORS, rate limiting, MIME/size validation, audit logs, encryption at rest (banking base64 Phase1 → Fernet prod), .env secrets only.

## Database
See `database.md` — UUID PKs, FKs, indexes, constraints, `created_at/updated_at`, soft delete, audit trail. Alembic migrations, SQLite fallback for dev (no pg required), Postgres prod.

## API
Versioned `/api/v1/*` — health, auth, companies, tenders, documents, pricing, audit, dashboard. Pagination, filtering, sorting, authz, request ID, structured logging.

## Frontend
React 18 + TypeScript + Vite + Tailwind + TanStack Query + Hook Form + Zod. Design tokens: GREEN verified, AMBER attention, RED critical, BLUE info, GREY unknown. Loading/empty/error/offline/processing states. Relative API baseURL → Vite proxy → E2B preview friendly.

## Queue / Worker
API → Redis Queue → Worker → DB/Storage. OCR, AI extraction, price search, notifications, deadline reminders. Retries with limits, no infinite loops.

## Offline-First (Phase 8)
Flutter scanner (edge/deskew/blur/shadow), offline DB, sync queue, conflict detection.

## Business Rules Enforced
1. Never invent tender/price/supplier data
2. Never silently resolve conflicts
3. Never auto-submit
4. Never fabricate signature
5. Never LLM-only arithmetic
6. Every AI field has evidence
7. Every material change audited
8. Human approval for commercial decisions

## Deployment
`docker-compose.yml` → api (8000), web (5173), worker, postgres (5432), redis (6379). Healthchecks, volumes, non-root, env vars.

## Current Phase
**Phase 1 Foundation — DONE:** Auth, RBAC, Companies (multi-isolation, encrypted banking), Tenders (16-state workflow, NAD), Documents (hash dedup, MIME, audit), Pricing utils (VAT, landed, margin vs markup, BoQ validation — tested), Audit, Dashboard, Storage abstraction, Worker placeholder, Tests.
**Next:** Phase 2 Tender Core (source registry, calendar), Phase 3 OCR pipeline, Phase 4 Compliance, Phase 5 Pricing waterfall.

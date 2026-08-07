# MTS TenderPro AI — Repository & Architecture Audit
**Date:** 2026-08-07 (Africa/Windhoek)  
**Auditor:** Lead Architect (Agent Mode)  
**Repository:** /home/user (empty workspace)

---

## 1. CURRENT PROJECT STRUCTURE

```
/home/user/
├── (empty — no files, no hidden config)
```

**Result:** `pwd` = `/home/user`, `ls -la` shows only `.` and `..`, `find . -maxdepth 3 -type f` returns 0 files. No `package.json`, `pyproject.toml`, `requirements.txt`, `docker-compose.yml`, `Dockerfile`, `.env.example`, `README.md`, `src/`, `apps/`, `api/`, `frontend/`, `database/`, `tests/`.  
**Conclusion:** Greenfield repository — Phase 0 confirms no existing code to preserve or migrate.

## 2. CURRENT TECHNOLOGY STACK

**Existing:** None. No lockfiles, no Docker, no DB, no frontend/backend framework detected.  
**Implication:** Full freedom to adopt recommended production stack without compatibility constraints. Choice must satisfy Namibia-only, private, offline-capable, evidence-driven requirements.

## 3. EXISTING FEATURES

**None.** No authentication, no company profiles, no tender CRUD, no document handling, no OCR, no pricing, no compliance, no dashboards.

## 4. DATABASE ARCHITECTURE

**None.** No PostgreSQL instance, no migrations, no schemas, no ORMs, no seed data.  
**Risk if delayed:** All downstream domains (tenders, BOQ, suppliers, compliance) block on data model. Must design DB-first (Section 7) with proper UUIDs, FKs, constraints, indexes.

## 5. AUTHENTICATION

**None.** No users table, no password hashing, no JWT/session, no MFA, no RBAC, no device management.  
**Requirement:** Must implement MFA-ready, RBAC from Day 1 (Section 9) — Owner/Admin + future roles (Tender Manager, Procurement Officer, Finance/Compliance/Bid Reviewer, Read-Only).

## 6. API ARCHITECTURE

**None.** No REST endpoints, versioning, validation, pagination, or error handling.  
**Target:** REST `/api/v1/...` with versioning, Zod/Pydantic validation, consistent errors, filtering/sorting, authorization at handler level (Section 30).

## 7. FRONTEND ARCHITECTURE

**None.** No React/Vite/Tailwind, no component library, no state/query layer.  
**Target:** React + TypeScript + Vite + Tailwind + TanStack Query + React Hook Form + Zod (Section 4), shell with dashboard, tender list/detail, company profiles, document upload.

## 8. DOCKER / DEPLOYMENT

**None.** No `docker-compose.yml`, no health checks, no volumes, no env management.  
**Requirement:** Production-capable Compose with `api`, `web`, `worker`, `postgres`, `redis`, S3-compatible abstraction, non-root, health checks (Section 34).

## 9. AI / OCR CAPABILITIES

**None.** No OCR provider, no LLM abstraction, no embeddings, no RAG, no price search, no tender discovery adapters.  
**Requirement:** Provider interfaces `AIProvider`, `OCRProvider`, `TenderSourceProvider`, `PriceSearchProvider` etc. (Section 48-52). Real OCR via Tesseract/paddling + Mock Development Providers labeled explicitly. Never hallucinate prices/dates.

## 10. EXISTING TEST COVERAGE

**None.** No unit/integration/e2e tests, no CI, no coverage thresholds.  
**Requirement:** From Phase 1 — unit (calculations), integration (DB/API), workflow, pricing (VAT/margin/markup/landed), security (auth/RBAC/isolation) (Section 56).

## 11. TECHNICAL DEBT

**Zero inherited debt** (empty). Potential future debt if not disciplined: monolithic controllers, hard-coded NAD/VAT, LLM for arithmetic, silent conflict resolution, fake OCR, missing audit logs. Mitigation: strict schemas, deterministic business logic, audit trail from start.

## 12. RISKS

| Risk | Impact | Mitigation |
|---|---|---|
| No DB/migrations yet | Blocks all features | DB-first, Alembic/SqlAlchemy, deterministic reversible migrations |
| AI hallucination (prices/dates) | Legal/financial loss | Source-traceable evidence model, confidence, VERIFIED/UNKNOWN classifications, human review gate |
| Conflicting tender data (closing dates, BOQ qty) | Wrong submission | Conflict detection engine, never silent choose |
| Poor scans / handwriting / stamps | Low OCR accuracy | Staged pipeline + image quality analysis + human review |
| Supplier pricing volatility | Margin errors | Price waterfall + memory + RFQ + expiry tracking |
| Offline in Namibia (poor connectivity) | Data loss | Offline-first queue + sync + conflict detection |
| Scope creep (SaaS, multi-country) | Delays | Enforce Namibia-only, private, no subscriptions/billing |
| Security (bank data, certs encrypted) | Breach | Encryption at rest/transit, RBAC, hashing, audit logs, .env.example only |

## 13. WHAT CAN BE REUSED

Nothing to reuse — but opportunity to **reuse proven patterns** from recommended stack without legacy constraints. Will establish reusable foundations: config, logging, error handling, pagination, auth middleware, storage abstraction, queue abstraction.

## 14. WHAT MUST BE REFACTORED

N/A (nothing exists). **Anti-patterns to avoid proactively:** giant services, duplicated auth/DB logic, trusting client calculations, LLM arithmetic, hard-coded tender/supplier data, fake integrations presented as real.

## 15. WHAT IS MISSING — GAP ANALYSIS vs SPEC (§0-63)

**Foundation (Phase 1):** All — auth, RBAC, company profiles (multi-company isolation, encrypted banking), document storage, audit logging, dashboard, settings  
**Tender Core (Phase 2):** tender entity, status workflow (16 states), discovery/source registry, calendar/deadlines  
**Document Intelligence (Phase 3):** upload, OCR pipeline, layout/table detection, structured extraction, confidence/evidence, addendum diff, BOQ engine  
**Compliance/Bid (Phase 4):** requirement matrix, expiry alerts (90/60/30/14/7), company-tender matching, risk engine, Bid/No-Bid  
**Pricing (Phase 5):** BOQ pricing, normalization, price memory, waterfall, supplier DB, RFQ generator, quote comparison, cost model, margin/markup, VAT  
**Submission (Phase 6):** form auto-fill, submission builder (11 sections), final audit, export, tracking, awards  
**Intelligence (Phase 7):** RAG, embeddings, semantic search, similarity, AI assistant (source-grounded)  
**Mobile/Offline (Phase 8):** Flutter app, scanner (edge/deskew/blur), offline queue/sync, GPS, notifications  
**Cross-cutting:** security, backups/PITR, observability, tests, Docker, docs

## 16. RECOMMENDED TARGET ARCHITECTURE

```
┌─────────────────────┐
│  React Web (Vite)    │  Tailwind, TS, TanStack Query, Hook Form, Zod
│  Flutter Mobile      │  Offline-first, scanner
└──────────┬──────────┘
           │ REST / WebSocket ( /api/v1 )
┌──────────▼──────────┐
│  FastAPI (Python)    │  Pydantic, SQLAlchemy, Alembic, RBAC, Audit
│  API + Worker        │  Redis Queue (arq/celery), S3 Storage Abstraction
└──────────┬──────────┘
     ┌─────┼─────┐
┌────▼──┐ ┌▼───┐ ┌▼─────────┐
│Postgres│ │Redis│ │MinIO/S3  │  Postgres FTS → later OpenSearch if needed
│ Core  │ │Cache│ │Documents │  pgvector for embeddings
│  DB   │ │Queue│ │ Storage  │
└───────┘ └─────┘ └──────────┘
           │
     ┌─────▼──────┐
     │ AI Pipeline │  OCR (Tesseract) → Layout → Table → Extraction
     └─────┬──────┘  → Validation → Embeddings → Vector Search → RAG → LLM
           │           → Structured Output → Business Rules → Human Review
     ┌─────┼─────────────┐
   OCR   LLM/RAG    Price/Search Adapters
```

**Monorepo at /home/user:**
```
apps/
  api/          FastAPI + SQLAlchemy + Alembic + Workers
  web/          React + Vite + TS + Tailwind
packages/
  shared/       Config, logger, errors, pagination
  types/        Shared Zod/Pydantic schemas
database/
  migrations/   Alembic
infrastructure/
  docker/       Dockerfiles
tests/          Unit/integration/API
docs/           architecture, database, ai, deployment
```

**Bounded domains:** Identity & Access, Company Mgmt, Tender Discovery/Mgmt, Document Mgmt, OCR, Intelligence, Compliance, BOQ, Pricing, Suppliers, RFQs, Costing, Submission, Calendar, Notifications, Awards, Analytics, AI Assistant, Audit, Settings

**Database core:** users, roles, companies (+directors/contacts/capabilities/docs/certs/banks), tenders (+sources/docs/versions/addenda/requirements/contacts/locations/evaluation), boqs/boq_items (+sources/prices), suppliers (+contacts/products/quotes/history), rfqs/rfq_items/responses, compliance_requirements/checks, tender_costs/pricing/margins, submissions/awards/outcomes, notifications/calendar, ai_extractions/evidence/decisions/confidence, audit_logs

**Namibia-specific:** Currency NAD, Timezone Africa/Windhoek, configurable source registry (e-Gov, CPBN, NamPower/NamWater/TransNamib/Namport, UNAM/NUST, Regional Councils), VAT configurable & versioned, not hard-coded.

## 17. PHASED IMPLEMENTATION PLAN

**AUDIT DONE (Today 2026-08-07)** → Immediately start Phase 1 Foundation.

**Phase 1 — Foundation (Now):**
1. Init monorepo, .env.example, .gitignore, README, docker-compose (postgres, redis, api, web, worker)
2. FastAPI scaffolding: config, DB (SQLAlchemy), Alembic, health /health /ready, structured logging, CORS, error handling
3. Auth: users, roles, JWT, password hashing (bcrypt), MFA-ready, RBAC decorator, seed owner
4. Company profiles: companies + directors/contacts/capabilities/banks/certs/docs with encryption for banking, isolation
5. Document storage abstraction (S3-compatible → local filesystem dev, MinIO prod) + upload (PDF/DOCX/XLSX/JPEG/PNG/TIFF), hash, MIME, version
6. Audit logging middleware
7. Frontend shell: Vite+React+TS+Tailwind, auth pages, dashboard layout, company CRUD, tender placeholder, design system (GREEN/AMBER/RED/BLUE/GREY)
8. Tests: auth, RBAC, company isolation, document upload, VAT/margin formulas (deterministic)
9. Verify: `docker compose up`, migrations, tests, typecheck, lint

**Phase 2 — Tender Core (Next):** tender entity, status workflow (16 states, validated transitions), documents per tender, discovery/source registry, calendar/deadlines, dashboard priorities

**Phase 3 — OCR & Intelligence:** background job queue, OCR pipeline stages, table/BOQ extraction, evidence model, confidence, section classification, addendum diff

**Phase 4 — Compliance & Bid Decision:** compliance engine, expiry 90→0, company matching, Bid/No-Bid scoring, risk engine

**Phase 5 — Pricing:** BOQ pricing, price memory, waterfall, supplier DB + ranking, RFQ gen (Email/WhatsApp), quote comparison, landed cost, margin vs markup, VAT-aware

**Phase 6 — Submission:** auto-fill, builder 11 sections, final audit (blocks READY), export, submission/award tracking

**Phase 7 — Intelligence:** pgvector, chunking, embeddings, RAG, historical similarity, AI assistant (source-grounded)

**Phase 8 — Mobile & Offline:** Flutter, scanner (edge/deskew/blur/shadow), offline DB, sync queue with conflict detection, GPS, push

**Definition of Done per phase:** backend + DB + validation + security + audit + tests + UI + mobile/offline handling + AI validated + states (loading/empty/error/offline/processing/review) + persist + integrate (§62)

## 18. FIRST IMPLEMENTATION TASK

**Task: Phase 1 Foundation — Scaffolding + Auth + Companies + Documents + Audit + Shell**

**Steps:**
1. Create `.gitignore`, `.env.example`, `README.md`, `docker-compose.yml`
2. Scaffold `apps/api` (FastAPI, SQLAlchemy, Alembic, Pydantic, Redis, S3 abstraction, health, auth, companies, documents, audit)
3. Scaffold `apps/web` (Vite, React, TS, Tailwind, TanStack Query, router, auth, dashboard, companies)
4. Run migrations + seed owner
5. Tests + typecheck
6. Present live preview + files

**No destructive changes — greenfield build, so safe to create.**

**Provider strategy:** All external integrations behind interfaces with `DEVELOPMENT PROVIDER` mocks clearly labeled; deterministic logic in code (VAT, margin, BOQ totals via Python, not LLM).

**Next after Phase 1:** Phase 2 Tender Core — do not skip verification.

---

**Approval:** Proceed to Phase 1 implementation now. Audit saved to `/home/user/docs/ARCHITECTURE_AUDIT_2026-08-07.md`

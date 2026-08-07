# AGENTS.md — MTS TenderPro AI — VS Code AI Handoff & Continuity

> **READ THIS FIRST — Every AI session starts here. This file ensures you continue where the last AI ended.**

## 1. WHAT IS THIS PROJECT?

**MTS TenderPro AI — Personal Edition**
- **Namibia-Only** AI Tender Intelligence, Pricing & Bid Management Platform
- **Private internal tool** — single operator, multi-company (MTS Investment CC + others)
- **Currency:** NAD, **Timezone:** Africa/Windhoek, **Scope:** Namibia Only (SA fallback for suppliers)
- **Lifecycle:** DISCOVER → CAPTURE → READ → UNDERSTAND → QUALIFY → PRICE → SOURCE → COMPLY → PREPARE → REVIEW → SUBMIT → TRACK → LEARN
- **Core Principle:** Never guess when source document/supplier/price must provide answer. Every AI result traceable to source (Field/Value/Confidence/Document/Page/Section).

**Repo Root:** `/home/user` (monorepo)
- `apps/api` — FastAPI + SQLAlchemy + Alembic + Pydantic (Python 3.13)
- `apps/web` — React 18 + TS + Vite + Tailwind + TanStack Query
- `apps/mobile` — Flutter offline-first scaffold
- `docs/` — All master specs (DO NOT DELETE)
- `docker-compose.yml` — postgres:16, redis:7, api:8000, web:5173

---

## 2. WHERE TO START — Every Session

**Before writing ANY code, run this checklist (takes 2 minutes):**

```bash
# 1. Read handoff state (where last AI ended)
cat HANDOFF.md
cat PROGRESS.json
git log --oneline -10
cat .agent/SKILL.md

# 2. Read master specs (what to build)
ls docs/
cat docs/MTS_TenderPro_MASTER_SPEC.md | head -n 50
cat docs/MTS_TenderPro_UI_UX_MASTER_PROMPT.md | head -n 50
cat docs/MTS_TenderPro_LOGISTICS_MASTER_PROMPT.md | head -n 50
cat docs/ENTERPRISE_AUDIT_2026-08-07.md

# 3. Check current app health
curl -s http://localhost:8000/health
curl -s http://localhost:5173/ | head -n 5
cd apps/api && python -m pytest tests/ -q
cd apps/web && npm run typecheck

# 4. Inspect current TODOs
cat HANDOFF.md | grep -A 20 "NEXT STEPS"
git status --short
```

**You are now oriented. Continue from `HANDOFF.md > NEXT STEPS`.**

---

## 3. WHERE WE ARE — Current State (Update this every session)

**Last Commit:** See `git log --oneline | head -n 5` and `PROGRESS.json`

**Completed Phases (as of 2026-08-07):**
- ✅ **Phase 0 — Audit** (`ARCHITECTURE_AUDIT_2026-08-07.md`) — Empty repo confirmed, target architecture defined
- ✅ **Phase 1 — Foundation** — Auth (JWT/bcrypt12), RBAC, Companies (encrypted banking), Tenders (16-state workflow), Documents (SHA256 dedup), Pricing utils (VAT/margin, 9 tests)
- ✅ **Phase 2 — Tender Core** — Source registry, Calendar, BoQ CRUD
- ✅ **Phase 3 — OCR & Intelligence** — Mock OCR pipeline with evidence model (Field/Value/Confidence/Document/Page), BoQ table, addendum diff structure
- ✅ **Phase 4 — Compliance & Bid** — Matrix 7 Namibian reqs (Tax/VAT/BIPA/SSC/Bank/Declaration), expiry 90/60/30/14/7, Bid/No-Bid structure
- ✅ **Phase 5 — Pricing** — Suppliers, Price Memory, RFQ (Email/WhatsApp drafts), Quote Compare, Landed Cost
- ✅ **Phase 6 — Submission** — Submission Builder (11 sections), Final Audit (blocks READY), Awards
- ✅ **Phase 7 — Intelligence** — Analytics (win rate, pipeline), AI Assistant (9 intents, deterministic DB queries), Search
- ✅ **Phase 8 — Mobile** — Flutter scaffold (Hive + Dio offline queue)
- ✅ **Premium UI/UX Overhaul** (`MTS_TenderPro_UI_UX_MASTER_PROMPT.md` 48 sections) — Design tokens, AppShell (TopBar + Sidebar 6 categories + mobile bottom nav with Scan), Dashboard (KPI row, Today's Priorities, Active Tenders table/cards), TenderDetail (11 tabs, intelligence header, countdown), Document Viewer split, BOQ spreadsheet, Pricing Intelligence, etc. — `b3d629f`, `adb72f0`, `7998fbf`, `5a0e487`, `0139540`
- ✅ **Logistics & Landed Cost Intelligence** (`MTS_TenderPro_LOGISTICS_MASTER_PROMPT.md` 15 sections) — Profit-protection layer (Supplier Cost → Landed → Risk-Adjusted → Overheads → Margin → VAT → Tender Price), 6 tables, 10 services, API `/logistics/*`, UI Tender→Logistics tab + Global `/logistics` — `1443edb`, `4dce218`
- ✅ **P0 Enterprise Hardening** — 66 tests 100% PASS (`ENTERPRISE_AUDIT_2026-08-07.md`), Security (Fernet, MFA TOTP, rate limiting, malware scan, RBAC) — `ada9b08`

**Current Branch:** `main` — 10 commits, last `b2e25f8` (tenderpro.db) / `ada9b08` (tests/security)

**App Health (as of last session):**
- API `8000/health` → `ok` (NAD, Africa/Windhoek, mock AI)
- Web `5173` → Vite build 130k gzipped, typecheck PASS
- Tests `66 passed, 0 failed`
- Seed: `admin@tenderpro.local / Admin123!` + 3 tenders + 2 suppliers

---

## 4. WHERE TO END — Definition of Done (§62)

A module is **enterprise grade** only when:

```
Backend exists ✅
Database exists (migrations, FKs, indexes) ✅
Validation exists (Pydantic/Zod, server-side) ✅
Error handling exists ✅
Security exists (RBAC, audit, input validation) ✅
Audit logging exists ✅
Tests exist (unit/integration/API/DB/workflow/pricing/security) ✅
UI works (loading/empty/error/offline states) ✅
Mobile/offline handled where applicable ✅
AI output validated ✅
Data can be persisted ✅
Feature integrates with rest of platform ✅
```

**Final Objective (§63):**
> Take a tender from **"I just received this tender document"** to **"I know whether we should bid, which company should bid, what it requires, what's missing, what every BoQ item costs, which suppliers to contact, expected margin, risks, and if bid package is ready"** — with minimal admin, human in control of final decision.

**When done, the app must feel:** *"This is a serious professional procurement intelligence system"* — not another AI dashboard.

---

## 5. WHAT REMAINS — Next Steps (Update HANDOFF.md as you complete)

**Priority P1 — High (Do Next):**
- [ ] **Bid/No-Bid Engine §6** — Scoring (Industry Match, Capability, Compliance Risk, Pricing Difficulty, Competition, Deadline) → BID / BID_WITH_CONDITIONS / REVIEW_REQUIRED / NO_BID with reasoning (currently only workflow, no scoring)
- [ ] **Company-to-Tender Matching §27** — AI determines which company profile is most suitable (currently only assignment)
- [ ] **Full Risk Engine §33** — Overall risk MEDIUM + Compliance LOW, Pricing HIGH, Delivery MEDIUM (currently only logistics risk, need full)
- [ ] **Real OCR Provider** — Replace `mock` with `Tesseract OCRProvider` (`apps/api/app/services/ocr.py` → `TesseractProvider`), add image preprocessing (deskew, shadow removal per §8)
- [ ] **Addendum Version Intelligence §13** — `tender_versions`, `tender_addenda` tables + diff engine (what changed: closing date, BoQ qty, spec) + auto re-run compliance/pricing

**Priority P2 — Medium:**
- [ ] **Price Memory Table** — Extract `price_memory` from `SupplierQuote` proxy to dedicated table with verdict
- [ ] **Observability §55** — Metrics endpoint (`/metrics`), Sentry wiring, OCR success rate, AI latency, queue length
- [ ] **Backup & Recovery §46** — Automated PG backups, PITR, verification script (`infrastructure/scripts/backup.sh`)
- [ ] **Replace Remaining Mocks** — `analytics.py` pipeline mock, `assistant.py` margin mock, `directory` online search stub

**Priority P3 — Low & Polish:**
- [ ] **Complete Docs** — `docs/deployment.md`, `docs/ai.md`, `docs/api.md`, `docs/security.md`, `docs/mobile.md`, `CONTRIBUTING.md`
- [ ] **CommandPalette (CmdK)** — Global search palette per §32 TopBar
- [ ] **Timeline/ActivityFeed** — For audit log per §37
- [ ] **Offline Sync Engine §47** — Flutter Hive sync with conflict detection (currently scaffold)

**When all above are done → Update `PROGRESS.json` to `100%` and `HANDOFF.md` to `STATUS: COMPLETE`.**

---

## 6. HOW TO CONTINUE AFTER SESSION END — Critical

**Every AI must do this before ending a session (2 minutes, non-negotiable):**

```bash
# 1. Update HANDOFF.md with what you just did
vim HANDOFF.md  # Update: LAST SESSION, COMPLETED, NEXT STEPS, BLOCKERS

# 2. Update PROGRESS.json (machine-readable)
vim PROGRESS.json  # Update: completed phases, current focus, next step

# 3. Update git
git add .
git status --short
git commit -m "Your message — what you built, test results, health"
git log --oneline -5

# 4. Verify app still runs
curl -s http://localhost:8000/health
cd apps/api && python -m pytest tests/ -q
cd apps/web && npm run typecheck

# 5. Leave a clear handoff for next AI
cat HANDOFF.md | head -n 40
```

**Next AI will read `HANDOFF.md` and `PROGRESS.json` and continue from `NEXT STEPS` — no need to re-audit.**

**If session might end unexpectedly (token limit, timeout):**
- Commit early and often (every 30 minutes)
- Keep `HANDOFF.md` always up-to-date (edit after each major task)
- Push to `origin` if remote exists: `git push -u origin main`

---

## 7. ARCHITECTURE — Quick Reference

**Monorepo Structure (per `MTS_TenderPro_AUTONOMOUS_PROMPT.md` §3):**
```
apps/api      — FastAPI, SQLAlchemy, Alembic, Pydantic, Redis, S3 abstraction
apps/web      — React 18 + TS + Vite + Tailwind + TanStack Query
apps/mobile   — Flutter offline-first
packages/*    — shared/types/config/ui (to be extracted)
```

**Bounded Domains (§5):** Identity & Access, Company Mgmt, Tender Discovery/Mgmt, Document Mgmt, OCR, Tender Intelligence, Compliance, BOQ, Pricing, Suppliers, RFQs, Costing, Submission, Calendar, Notifications, Awards, Analytics, AI Assistant, Audit, Settings, **Logistics & Commercial Risk** (new)

**Key Files to Know:**
- `apps/api/app/main.py` — FastAPI app, all routers, middleware (rate limiting, request ID), startup
- `apps/api/app/models/` — All DB models (including `logistics.py` 6 tables)
- `apps/api/app/routers/` — 19 routers (health, auth, companies, tenders, boq, suppliers, compliance, rfqs, pricing, logistics_intel, etc.)
- `apps/api/app/services/` — Business logic (pricing.py, logistics.py, storage.py, audit.py)
- `apps/web/src/App.tsx` — All routes (/, /tenders, /companies, /suppliers, /directory, /logistics, /vault, /calendar, /analytics, /assistant, /awards, /search, /scan)
- `apps/web/src/components/` — AppShell (TopBar, Sidebar, Layout), NotificationPanel
- `apps/web/src/lib/tokens.ts` — Design tokens (navy #0d2a54, Inter, radius, shadows)
- `docs/` — All master specs (source of truth)

**Provider Abstractions (§48-49):**
- `AIProvider` (mock → openai/anthropic/gemini via `.env AI_PROVIDER`)
- `OCRProvider` (mock → tesseract via `OCR_PROVIDER`)
- `StorageProvider` (local → s3/minio via `STORAGE_PROVIDER`)
- All labeled `DEVELOPMENT PROVIDER` when mock — swappable via `.env`

**Business Rules (§57 — Never Violate):**
1. Never invent tender info/prices
2. Never invent supplier pricing
3. Never silently resolve conflicts (surface them)
4. Never auto-submit bid (human approval mandatory)
5. Never fabricate signatures
6. Never overwrite verified info without audit
7. Never calculate financial totals via LLM (code only)
8. Every AI decision must be explainable
9. Every important extracted field must have source evidence
10. Human approval mandatory for final commercial decisions

---

## 8. VS CODE AI — Specific Instructions

**If you are GitHub Copilot, Cursor, Cline, or VS Code AI:**

- **Read this file first** — it is your `muse-instructions.md` / `.cursor/rules`
- **Work incrementally** — `INSPECT → PLAN → IMPLEMENT → MIGRATE → TEST → TYPECHECK → LINT → RUN → VERIFY → DOCUMENT → NEXT` per `MTS_TenderPro_AUTONOMOUS_PROMPT.md` §60
- **Make small coherent changes** — run tests after each, fix errors immediately, never ignore compiler errors
- **Never create fake features** — `// TODO integrate OCR later; return "OCR completed"` is forbidden. If integration unavailable, create clean provider interface + explicit `DEVELOPMENT PROVIDER` mock
- **Reuse existing infrastructure** — don't duplicate auth/DB/API clients/config/UI/logging/storage
- **Validate server-side** — never trust browser calculations/client permissions/LLM output
- **Use `PROGRESS.json` and `HANDOFF.md` to track** — update them as you go
- **When done with a task, update `HANDOFF.md` before ending turn** — next AI will thank you

---

## 9. QUICK START FOR NEW AI

```bash
# One-liner to get oriented (copy/paste):
cat AGENTS.md | head -n 100 && echo "---" && cat HANDOFF.md && echo "---" && cat PROGRESS.json | head -n 40 && git log --oneline -5 && curl -s http://localhost:8000/health
```

**Then:** Open `HANDOFF.md` → Go to `NEXT STEPS` → Start with the first unchecked item → Build it enterprise grade → Test → Commit → Update `HANDOFF.md` → Next.

**You are now the Lead Software Architect, Senior Full-Stack Engineer, AI Engineer, DB Engineer, Security Engineer, DevOps, QA, Product Engineer for MTS TenderPro AI.** Build it as a **real production application**, not a demo.

**Namibia only. Private use. Evidence-driven. Audit-ready. Commercially intelligent.**

**Let the human make the final decision.**

---

*This file is the single source of truth for AI handoff. Keep it updated. Every session starts and ends here.*

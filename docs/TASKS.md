# MTS TenderPro AI — Feature Task List

Generated: 2026-08-08
Baseline: 279 backend tests PASS, web typecheck PASS

## Legend
- [ ] = Not started
- [x] = Complete
- [!] = In progress
- Priority: CRITICAL > HIGH > MEDIUM > LOW

---

## BYOK — Bring Your Own Key (AI Provider Management)

### Core
- [ ] **BYOK-01**: Key Inspector — detect provider from pasted key (OpenAI, Anthropic, Groq, OpenRouter, Azure, etc.)
- [ ] **BYOK-02**: Encrypted Secrets Vault — AES-GCM encryption with MASTER_KEY, rotation-ready
- [ ] **BYOK-03**: Provider Registry — `ai_providers` DB table, default provider selection, health-test
- [ ] **BYOK-04**: System Prompts — `ai_prompts` DB table, Namibia-specific default prompt
- [ ] **BYOK-05**: First-run Wizard — web modal for initial provider setup
- [ ] **BYOK-06**: Provider CRUD API — inspect, create, update, delete providers
- [ ] **BYOK-07**: Connectivity test — gated by ALLOW_OUTBOUND_PROVIDER_TESTS
- [ ] **BYOK-08**: Auto-import from env — OPENAI_API_KEY, ANTHROPIC_API_KEY on startup

### Security
- [ ] **BYOK-09**: Never log keys — mask before returning to client
- [ ] **BYOK-10**: RBAC — Owner/Admin only for provider management
- [ ] **BYOK-11**: Audit log — every provider change recorded

---

## Subscription & Billing (NAD)

### Data Model
- [ ] **BILL-01**: `plans` table — name, onboarding_fee_cents, monthly_fee_cents, vat_rate_bps
- [ ] **BILL-02**: `subscriptions` table — company_id, plan_id, status, billing dates
- [ ] **BILL-03**: `invoices` table — company_id, kind (onboarding/recurring), amounts, status
- [ ] **BILL-04**: `payments` table — invoice_id, provider (manual_eft/gateway), proof_url
- [ ] **BILL-05**: `bank_details` table — EFT instructions for checkout

### Backend
- [ ] **BILL-06**: Signup endpoint — create owner + company + draft subscription + onboarding invoice
- [ ] **BILL-07**: Plans API — get default plan, VAT details
- [ ] **BILL-08**: Bank details API — active EFT instructions
- [ ] **BILL-09**: Subscription API — status, invoices for authenticated company
- [ ] **BILL-10**: Payment upload — manual EFT proof-of-payment
- [ ] **BILL-11**: Admin API — approve payments, suspend/cancel, edit plans
- [ ] **BILL-12**: Recurring billing worker — daily cron for monthly invoices
- [ ] **BILL-13**: Grace period + auto-suspend logic
- [ ] **BILL-14**: Sequential gapless invoice numbering

### Frontend
- [ ] **BILL-15**: Landing page — one plan, NAD pricing, FAQ, CTA
- [ ] **BILL-16**: Signup page — owner details, company basics, terms consent
- [ ] **BILL-17**: Checkout page — EFT details, proof upload
- [ ] **BILL-18**: Billing dashboard — subscription status, invoices table
- [ ] **BILL-19**: Admin subscriptions panel — filters, approvals, actions

### Seed Data
- [ ] **BILL-20**: Seed single plan (NAD 250,000 onboarding + NAD 2,500/month)
- [ ] **BILL-21**: Seed bank details for EFT

---

## Security Hardening (Readiness)

### RLS (Row Level Security)
- [ ] **SEC-001**: Postgres roles — tenderpro_owner + app_user (NOBYPASSRLS)
- [ ] **SEC-002**: RLS policies on all tenant tables (company_id)
- [ ] **SEC-003**: Session var binding — app.current_company_id per transaction
- [ ] **SEC-004**: CI guard — reject new tenant table without RLS policy
- [ ] **SEC-005**: Cross-tenant negative tests (read/write/join/aggregate)

### Upload Safety
- [ ] **SEC-010**: ClamAV scan pipeline — quarantine → scan → promote
- [ ] **SEC-011**: Magic-byte MIME sniffing — extension mismatch reject
- [ ] **SEC-012**: Pre-signed URLs — short TTL, no public buckets
- [ ] **SEC-013**: PDF sanitization before OCR (strip JS/embedded files)

### Auth Hardening
- [ ] **SEC-020**: Email verification + password reset flow
- [ ] **SEC-021**: TOTP 2FA (enforced for Owner/Admin)
- [ ] **SEC-022**: Session/device list + revoke, idle/absolute expiry
- [ ] **SEC-023**: Account lockout after failed attempts

### API Robustness
- [ ] **API-001**: Idempotency-Key on all POST/PUT mutations
- [ ] **API-002**: Error envelope + machine codes + human messages
- [ ] **API-003**: Pagination defaults/limits, stable sort keys

---

## Deployment (Cloudflare)

- [ ] **DEPLOY-01**: Pages Functions proxy — /api/* → backend origin
- [ ] **DEPLOY-02**: SPA routing fallback (_redirects)
- [ ] **DEPLOY-03**: Cache headers + security headers (_headers)
- [ ] **DEPLOY-04**: wrangler.toml for Pages Functions
- [ ] **DEPLOY-05**: GitHub Actions workflow — auto-deploy on push to main
- [ ] **DEPLOY-06**: Cloudflare Tunnel config in docker-compose

---

## UI Polish

- [ ] **UI-001**: ShortcutTicker — always-visible shortcut strip (marquee)
- [ ] **UI-002**: First-run wizard modal — BYOK setup
- [ ] **UI-003**: Provider management page (Admin)
- [ ] **UI-004**: Landing page (public, marketing)
- [ ] **UI-005**: Signup + Checkout flow

---

## Implementation Priority

### Wave 1 (CRITICAL — Do Now)
1. BYOK-01..06 — Key Inspector + Secrets Vault + Provider Registry
2. BYOK-09..11 — Security + RBAC + Audit
3. SEC-010..11 — Upload safety (already partially done, add AV)

### Wave 2 (HIGH — Next)
4. BILL-01..14 — Billing data model + API
5. BILL-15..19 — Billing frontend
6. SEC-001..05 — RLS (when migrating to PostgreSQL)

### Wave 3 (MEDIUM — Later)
7. DEPLOY-01..06 — Cloudflare deployment
8. UI-001..005 — UI polish
9. SEC-020..023 — Auth hardening

### Wave 4 (LOW — Future)
10. BILL-20..21 — Seed data (after DB decisions)
11. SEC-013 — PDF sanitization
12. API-001..003 — API robustness (idempotency, error envelope)

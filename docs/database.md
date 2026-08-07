# Database Design — MTS TenderPro AI

**Engine:** PostgreSQL 16 prod, SQLite dev fallback. ORM: SQLAlchemy 2.0, Alembic migrations.

## Core Entities

### Identity
- `users` (id UUID PK, email unique, hashed_password, full_name, role, is_active, mfa_enabled, timestamps)
- `roles`, `permissions` (future RBAC matrix)

### Companies (Multi-company isolation)
- `companies` (id, owner_id FK users, registered_name, trading_name, reg_number, bipa_info, type, date_established, physical/postal address, contact, tin/vat, bank encrypted, industries/product_categories/services/areas, is_active, timestamps)
- `company_directors` (id, company_id FK cascade, full_name, id_number, role, share_percentage, is_shareholder)
- `company_certificates` (id, company_id, type, number, issued/expiry dates, status, document_id FK)
- `company_documents` (id, company_id, filename, mime, size, hash_sha256 indexed, storage_path, document_type, version, uploaded_by, timestamps)

### Tenders
- `tenders` (id, company_id nullable FK, owner_id FK, tender_number indexed, title, procuring_entity, source/url, publication/closing date+time, site_visit, clarification_deadline, submission_method/address, estimated_value Numeric 15,2 currency NAD, category, location, status 16 states, bid_decision, bid_score, risk_score, notes, is_archived, timestamps)
- `tender_documents` (id, tender_id FK cascade, filename, mime, size, hash, storage_path, document_type, version, page_count, ocr_status, ocr_confidence, uploaded_by, timestamps)
- `boq_items` (id, tender_id, item_number, description, specification, unit, quantity Numeric 12,3, unit_price Numeric 15,2, total_price, vat_included, source_page, confidence, status UNPRICED/PRICED/VERIFIED/NOT_VERIFIED)

### Future (Phases 2-6)
- `suppliers`, `supplier_contacts`, `supplier_products`, `supplier_quotes`, `supplier_price_history`
- `rfqs`, `rfq_items`, `rfq_responses`
- `compliance_requirements`, `compliance_checks`
- `tender_costs`, `tender_pricing`, `tender_margins`
- `tender_submissions`, `tender_awards`, `tender_outcomes`
- `calendar_events`, `notifications`, `ai_extractions`, `ai_evidence`, `ai_decisions`, `audit_logs`

### Audit
- `audit_logs` (id, user_id FK, action, entity_type/id, previous/new values, source, ai_origin HUMAN/AI, request_id, created_at)

## Design Principles
- UUID PKs, FKs with cascade where appropriate, indexes on email/hash/tender_number/status/dates
- Numeric for money/qty (no float), check constraints
- Timestamps `server_default=func.now()` + `onupdate`
- Soft delete (`is_active`, `is_archived`)
- Encryption for banking (base64 Phase1 → Fernet via ENCRYPTION_KEY prod)
- Deterministic migrations, reversible, never delete data to pass migration

## Example — Tender Workflow
DISCOVERED → SCREENING → REVIEWING → BID_NO_BID → DOCUMENT_ANALYSIS → RFQS_SENT → PRICING → COMPLIANCE → INTERNAL_REVIEW → READY → SUBMITTED → AWAITING_AWARD → AWARDED/LOST/CANCELLED/WITHDRAWN — validated server-side, allows backward.

## Seeded Data
- Owner: `admin@tenderpro.local` / `Admin123!`
- Company: `MTS Investment CC` (CC/2020/01234) — Windhoek, NAD, VAT 9876543
- Tenders: TND-2026-001 (Medical Equipment), WIND-2026-042 (NamWater PVC)

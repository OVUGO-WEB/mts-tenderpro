# MTS TenderPro AI — Personal Edition

## Namibia-Only AI Tender Intelligence, Pricing & Bid Management Platform

**MASTER PRODUCT & DEVELOPMENT SPECIFICATION**

**Product Name:** MTS TenderPro AI — Personal Edition  
**Edition:** Private / Internal Business Use  
**Geographic Scope:** Namibia Only  
**Primary Currency:** Namibian Dollar (NAD)  
**Primary User:** Single operator / owner  
**Business Model:** Internal operational tool — no SaaS, no subscriptions, no external customers  
**Primary Objective:** Discover, analyse, price, qualify, prepare and manage Namibian tenders and RFQs across the user's own companies.

---

Full specification as provided 2026-08-07 — 63 sections covering Vision through Definition of Done.

> Core Principle: **READ EVERYTHING. UNDERSTAND EVERYTHING. VERIFY EVERYTHING. PRICE EVERYTHING. FLAG WHAT IS UNKNOWN. PREPARE EVERYTHING. LET THE HUMAN MAKE THE FINAL DECISION.**

> **Namibia only. Private use. Evidence-driven. Audit-ready. Commercially intelligent.**

*Original master spec preserved in workspace. See also `MTS_TenderPro_AUTONOMOUS_PROMPT.md` for build instructions.*

---

## 0. CORE PRODUCT VISION

Build a **private, AI-powered tender operating system for Namibia** that turns tender documents into actionable bid opportunities.

Lifecycle: **DISCOVER → CAPTURE → READ → UNDERSTAND → QUALIFY → PRICE → SOURCE → COMPLY → PREPARE → REVIEW → SUBMIT → TRACK → LEARN**

Principle: **Never guess when the source document, supplier, historical price, or user must provide the answer.** Every AI result traceable to source.

## 1. OWNERSHIP & OPERATING MODEL

Private internal app, single operator, multi-role ready (Owner, Tender Manager, Procurement Officer, Finance Reviewer, Compliance Reviewer, Bid Reviewer, Read-Only). No SaaS billing.

## 2. MULTI-COMPANY PROFILE MODEL

Isolated Company Profiles with Corporate Information, Tax & Compliance, Banking (encrypted), Capabilities (industries, products, equipment, personnel, certifications, past projects, turnover, capacity).

## 3-5. NAMIBIA-ONLY SOURCE INTELLIGENCE / DISCOVERY / RELEVANCE

Configured source registry (e-Gov, CPBN, ministries, SOEs, UNAM/NUST, etc.). Each tender: ID, source, dates, entity, number, category, value, location, submission method, suitability + Relevance Score 87/100 with explainability.

## 6. BID / NO-BID INTELLIGENCE

Eligibility, Commercial Viability, Operational Capacity, Risk → `BID | BID WITH CONDITIONS | REVIEW REQUIRED | NO-BID` with reasoning, never auto-submit/reject.

## 7-10. INGESTION / MOBILE SCANNER / OCR / STRUCTURE-AWARE UNDERSTANDING

PDF, scanned PDF, JPEG/PNG/TIFF, DOCX/XLSX, camera photos, multi-page books. Mobile scanner: edge detection, deskew, blur/shadow detection. OCR pipeline: Image Quality → Preprocess → OCR → Layout → Table → Classification → Field Extraction → Validation → Confidence → Human Review. Classify 20+ section types into structured data.

## 11-13. SOURCE-TRACEABLE AI / CONFLICT DETECTION / ADDENDUM INTELLIGENCE

Every fact: Field, Value, Confidence, Document, Page, Section, Location, Method, Last Verified. Conflict detection across pages/addenda. Versioned tenders with diff + auto re-run of compliance/pricing/risk.

## 14-24. BOQ & PRICING INTELLIGENCE

BOQ as independent pricing objects with row/col preservation. Pricing waterfall: Internal Memory → Approved Suppliers → Online Intelligence → Supplier RFQ → Manual Override. Never invent prices. Landed Cost = Purchase + VAT + Transport + Insurance + Handling + … → Selling Price = Landed + Margin + Risk. VAT/tax configurable, markup vs margin distinguished, scenarios (conservative/competitive/target/aggressive).

## 25-28. COMPLIANCE / EXPIRY / COMPANY MATCHING / FORM AUTO-FILL

Compliance matrix PASS/FAIL/MISSING/EXPIRED/EXPIRING/REVIEW/N_A. Expiry alerts 90/60/30/14/7 days. Company-to-tender matching with reasons. Auto-fill once, never fabricate signatures.

## 29-33. DOCUMENT MGMT / RFQ / QUOTE COMPARISON / COST MODEL / RISK ENGINE

Version control, OCR, full-text search, expiry tracking. RFQ generation + tracking (sent/delivered/replied/overdue). Line-by-line quote comparison (price, VAT, delivery, warranty). Full tender cost model. Risk scoring (compliance, pricing, delivery, commercial).

## 34-36. WORKFLOW / SUBMISSION BUILDER / FINAL AUDIT

DISCOVERED → SCREENING → REVIEWING → BID/NO-BID → ANALYSIS → RFQs → PRICING → COMPLIANCE → REVIEW → READY → SUBMITTED → AWAITING_AWARD → AWARDED/LOST with backward moves. Submission builder 11 sections. Final audit blocks READY on critical failures.

## 37-40. QC / CALENDAR / REMINDERS / AWARD TRACKING

Document QC (missing/duplicate/unreadable, OCR anomalies, totals). Countdowns, smart reminders. Award tracking + lessons learned.

## 41-42. LEARNING / NL ASSISTANT

Historical analytics, tender similarity, supplier intelligence, RAG assistant with source evidence, hallucination control (VERIFIED/INFERRED/ESTIMATED/UNKNOWN/REQUIRES_REVIEW).

## 43-46. SAFETY / AUDIT / SECURITY / BACKUP

Never invent tender data/prices. Audit trail (user, time, old/new, source, AI/human, version). MFA, RBAC, encryption at rest/transit, secrets, rate limiting, secure uploads, encrypted backups, PITR.

## 47-48. OFFLINE-FIRST / MOBILE

Offline view/capture/queue prices/notes/RFQs → sync with conflict detection. Flutter mobile.

## 49-50. DASHBOARD / ARCHITECTURE

Today's priorities, financial, performance. Flutter → REST/WS → FastAPI/NestJS → Postgres/Redis/Object Storage → AI Pipeline (OCR/LLM/Search).

## 51-56. DB / AI / SEARCH / OBSERVABILITY / TESTING

Entities: companies, tenders, BOQs, suppliers, RFQs, compliance, costs, submissions, notifications, ai_extractions, audit_logs, users/roles. Hybrid AI: OCR → Extraction → Validation → Chunking → Embeddings → Vector Search → RAG → LLM → Structured Output → Rules → Review. PostgreSQL FTS + semantic, observability, full test pyramid (unit/integration/e2e/OCR/pricing/security).

## 57-63. BUSINESS RULES / UX / MASTER VIEW / PHILOSOPHY / PHASES / DONE

10 critical rules (never invent, never silent resolve, never auto-submit, never fabricate signature, never LLM-only totals, always explainable). UX: GREEN/AMBER/RED/BLUE/GREY. Master tender view. Production philosophy. 7-phase incremental build. Definition of Done: backend, DB, validation, security, audit, tests, UI, mobile/offline, AI validated, states handled, persistable, integrated.


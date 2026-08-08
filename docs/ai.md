# MTS TenderPro AI — AI Architecture

## Provider Abstraction Layer

All AI providers follow the same pattern:
- Interface/base class with swappable implementations
- Mock provider labeled `DEVELOPMENT PROVIDER`
- Real provider wired via `.env` config

```
AIProvider (mock → openai/anthropic/gemini via .env AI_PROVIDER)
OCRProvider (mock → tesseract via .env OCR_PROVIDER)
PriceSearchProvider (mock → historical via .env PRICE_SEARCH_PROVIDER)
```

## AI Decision Engines

### 1. Bid/No-Bid Engine (§6)

**File:** `apps/api/app/services/bid_decision.py`

Scores 4 weighted factors:
- Eligibility (25%): registration, certificates, industry/location
- Commercial Viability (25%): BoQ pricing coverage, value feasibility
- Operational Capacity (20%): deadline, document readiness
- Risk (30%): compliance gaps, supplier dependency

Output: `BID` | `BID_WITH_CONDITIONS` | `REVIEW_REQUIRED` | `NO_BID`

### 2. Company-to-Tender Matching (§27)

**File:** `apps/api/app/services/company_matching.py`

Scores all companies across 5 factors:
- Industry Match (30%), Capability Match (25%), Location Match (15%)
- Compliance Readiness (20%), Registration Completeness (10%)

Output: Ranked list with match %, formula, strengths/gaps.

### 3. Full Risk Engine (§33)

**File:** `apps/api/app/services/risk.py`

4 risk dimensions:
- Compliance (30%), Pricing (30%), Delivery (25%), Commercial (15%)

Output: Overall `LOW` | `MEDIUM` | `HIGH` | `CRITICAL` + per-dimension breakdown.

### 4. Price Search (§P2)

**File:** `apps/api/app/services/price_memory.py`

Verdict system: `RECOMMENDED` | `ACCEPTABLE` | `REVIEW_NEEDED` | `STALE`

Based on: confidence, source type, age, supplier reliability.

## Evidence Model (§11)

Every AI extraction stores:
- `field`, `value`, `confidence` (0-1)
- `document` (filename), `page`, `section`
- `status`: `Verified` | `REQUIRES_REVIEW` | `FAILED`

## Business Rules (§57)

1. Never invent tender info/prices
2. Never invent supplier pricing
3. Never silently resolve conflicts
4. Never auto-submit bid
5. Never fabricate signatures
6. Never overwrite verified info without audit
7. Never calculate financial totals via LLM (code only)
8. Every AI decision must be explainable
9. Every important extracted field must have source evidence
10. Human approval mandatory for final commercial decisions

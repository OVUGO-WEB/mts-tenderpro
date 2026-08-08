"""
Support Knowledge Base Seeder

Seeds initial support articles for the AI concierge.
Run with: python -m app.seed_support
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..database import SessionLocal
from ..models.support import SupportArticle, SupportChunk

ARTICLES = [
    {
        "title": "Getting Started with TenderPro",
        "url": "/docs/deployment",
        "content": """# Getting Started with TenderPro

## Quick Start
1. Sign up at /signup with your company details
2. Pay the onboarding fee (NAD 250,000) via EFT
3. Once activated, access all features at /dashboard

## First Login
- Use your email and password created during signup
- Default role: Owner (full access)
- You can invite team members as Tender Managers

## Dashboard Overview
- Active tenders with countdown timers
- Compliance progress per tender
- Pricing status (BoQ items pending)
- Risk assessment scores

## System Requirements
- Modern browser (Chrome, Firefox, Safari, Edge)
- PDF reader for document viewing
- Stable internet connection for AI features""",
    },
    {
        "title": "Uploading Documents",
        "url": "/tenders",
        "content": """# Uploading Documents

## Supported Formats
- PDF (tender documents, contracts)
- DOCX (Word documents)
- XLSX (spreadsheets, BoQ)
- JPEG, PNG, TIFF (scanned documents)

## Upload Process
1. Navigate to the tender's Documents tab
2. Click "Upload" or drag-and-drop files
3. Maximum file size: 50MB per file
4. Files are automatically scanned for malware (AV)
5. OCR processing begins automatically after upload

## OCR Pipeline
1. Image Quality Check
2. Preprocessing (deskew, contrast enhancement)
3. Text Extraction (Tesseract or mock)
4. Layout Analysis
5. Table Detection
6. Field Extraction with Confidence Scores

## Document Status
- PENDING: Awaiting OCR
- PROCESSING: OCR in progress
- DONE: Ready for review
- REQUIRES_REVIEW: Low confidence extractions
- FAILED: Processing error

## Tips for Best Results
- Use high-resolution scans (300 DPI)
- Ensure text is clearly visible
- Avoid skewed or rotated images
- Clean, flat documents work best""",
    },
    {
        "title": "Understanding BoQ (Bill of Quantities)",
        "url": "/tenders",
        "content": """# Understanding BoQ (Bill of Quantities)

## What is a BoQ?
A Bill of Quantities is a tender document listing all items, materials, and work required with their quantities and specifications.

## BoQ Workspace
- Spreadsheet-like interface for viewing and editing
- Columns: Item #, Description, Specification, Unit, Qty, Cost, Total, Landed
- Status per item: UNPRICED, PRICED, VERIFIED, NOT_VERIFIED

## Pricing Items
1. Click on an item to edit
2. Enter unit cost (excluding VAT)
3. System calculates: Total = Quantity × Unit Cost
4. VAT (15%) added automatically
5. Landed cost includes delivery and import duties

## Import Suppliers
- Link supplier quotes to BoQ items
- Compare multiple suppliers per item
- Track price history across tendents

## Totals Verification
- Subtotal: Sum of all line items (excl. VAT)
- VAT: 15% of subtotal (configurable)
- Grand Total: Subtotal + VAT
- Cross-check with tender document totals""",
    },
    {
        "title": "Bid/No-Bid Decision Engine",
        "url": "/tenders",
        "content": """# Bid/No-Bid Decision Engine

## Overview
The AI-powered decision engine scores tenders across four factors to recommend whether to bid.

## Scoring Factors
1. **Eligibility (25%)**: Registration, certificates, industry match, location
2. **Commercial Viability (25%)**: BoQ pricing coverage, value feasibility
3. **Operational Capacity (20%)**: Deadline feasibility, document readiness
4. **Risk (30%)**: Compliance gaps, supplier dependency, logistics

## Verdicts
- **BID**: Score >= 70, no conditions
- **BID_WITH_CONDITIONS**: Score >= 50, some conditions apply
- **REVIEW_REQUIRED**: Score >= 30, significant unknowns
- **NO_BID**: Score < 30, not recommended

## How to Use
1. Open a tender and go to Overview
2. Click "Re-evaluate" in the AI Recommendation section
3. Review factor scores and reasoning
4. Check blockers, conditions, and unknowns
5. Make your final decision (human approval always required)

## Re-evaluation
- Results are deterministic (same inputs = same score)
- Re-evaluate after adding documents or pricing
- Evidence sources shown for every factor""",
    },
    {
        "title": "Billing and Subscriptions",
        "url": "/billing",
        "content": """# Billing and Subscriptions

## Pricing (Namibia Only)
- **Onboarding Fee**: NAD 250,000 once-off
- **Monthly Subscription**: NAD 2,500/month
- **VAT**: 15% (added to all invoices)
- **Payment Method**: EFT (bank transfer)

## Onboarding Flow
1. Sign up at /signup with company details
2. Receive onboarding invoice with unique EFT reference
3. Pay via EFT to the displayed bank account
4. Upload proof of payment
5. Admin confirms payment → account activated
6. Welcome email with training resources

## Monthly Billing
- Invoices issued on your billing date (monthly anniversary)
- Payment terms: Due on receipt (or Net 7 if configured)
- Grace period: 7 days after due date
- After grace: Account suspended to read-only

## Managing Billing
- View invoices at /billing
- Download receipts
- Update billing contact
- View payment history

## Suspension & Reactivation
- Past-due invoices trigger grace period
- After grace expires: read-only access
- Pay overdue invoice to reactivate
- Contact support for payment issues

## Always-On Support
- Phone: +264 81 692 8097
- Available during business hours (CAT, UTC+2)
- Emergency after-hours for critical issues""",
    },
    {
        "title": "Bring Your Own Key (BYOK)",
        "url": "/providers",
        "content": """# Bring Your Own Key (BYOK)

## What is BYOK?
BYOK lets you use your own AI provider API keys instead of the built-in mock provider.

## Supported Providers
- OpenAI (GPT-4o, GPT-4o-mini, o1)
- Anthropic (Claude 3.5 Sonnet, Claude 3 Haiku)
- Groq (Llama 3.3, Mixtral)
- OpenRouter (multi-provider)
- Google AI Studio (Gemini)
- Cohere (Command R)
- Mistral (Mistral Large)
- Azure OpenAI (requires endpoint URL)
- Local Ollama (offline, self-hosted)

## Setup Process
1. Go to Admin → AI Providers
2. Click "Add Provider"
3. Paste your API key
4. System auto-detects the provider
5. Confirm or override detection
6. (Optional) Test connectivity
7. Save as default provider

## Security
- Keys are encrypted with AES-GCM (never stored in plaintext)
- Keys are never logged or returned in API responses
- Only Owner/Admin can manage providers
- Key rotation: simply update the stored key

## Provider Fallback
- If primary provider fails, system uses mock provider
- Configure multiple providers for redundancy
- Monitor provider health in admin dashboard

## Local Models (Offline)
- Install Ollama locally for offline AI
- No API key required
- Set base_url to http://localhost:11434
- Works without internet connection""",
    },
    {
        "title": "Troubleshooting Common Issues",
        "url": "/support",
        "content": """# Troubleshooting Common Issues

## OCR Processing Stuck
- Check document format (PDF, DOCX, XLSX, JPEG, PNG, TIFF)
- Ensure file is under 50MB
- Verify scan quality (300 DPI recommended)
- Check Documents tab for status: PENDING → PROCESSING → DONE
- If FAILED: re-upload or contact support

## Login Issues
- Verify email and password
- Check if account is activated (onboarding payment confirmed)
- Clear browser cache and cookies
- Try password reset if needed

## Upload Rejected
- Check file type (only PDF, DOCX, XLSX, JPEG, PNG, TIFF allowed)
- Verify file is not corrupted
- Check file size (max 50MB)
- Ensure file passes AV scan (no malware)

## Account Suspended
- Usually due to overdue invoice
- Check /billing for outstanding invoices
- Pay overdue amount to reactivate
- Contact support for payment disputes

## AI Features Not Working
- Check if BYOK provider is configured
- Verify provider health in Admin → AI Providers
- Mock provider works without configuration
- Check internet connectivity for cloud providers

## Performance Issues
- Use modern browser (Chrome, Firefox, Safari, Edge)
- Clear browser cache
- Check internet connection speed
- Large PDFs may take time to process

## Contact Support
- Always-on line: +264 81 692 8097
- Include: browser, OS, steps to reproduce
- Screenshots help us resolve faster""",
    },
    {
        "title": "Compliance Matrix",
        "url": "/tenders",
        "content": """# Compliance Matrix

## Overview
The compliance matrix tracks all tender requirements and your company's ability to meet them.

## Requirement Types
- **Tax Clearance Certificate**: Valid tax compliance from Inland Revenue
- **VAT Registration**: Active VAT registration with number
- **BIPA Registration**: Business and Intellectual Property Authority
- **Social Security**: Valid Social Security Commission certificate
- **Bank Confirmation**: Letter from your bank
- **Declaration**: Signed declaration of non-collusion

## Status Values
- **PASS**: Requirement met with valid document
- **FAIL**: Requirement not met or document invalid
- **MISSING**: No document uploaded
- **EXPIRED**: Document past validity date
- **EXPIRING**: Document expires within 30 days
- **REVIEW**: Needs manual review
- **N/A**: Not applicable to this tender

## Managing Compliance
1. Go to tender → Compliance tab
2. View all requirements with current status
3. Upload documents for missing/expired items
4. System validates expiry dates automatically
5. Expiry alerts at 90, 60, 30, 14, 7 days

## Compliance Score
- Percentage of requirements with PASS status
- Shown in tender intelligence header
- Tracked over time as documents are added

## Common Issues
- Expired certificates: upload renewed versions
- Missing bank confirmation: request from your bank
- VAT status mismatch: verify with Inland Revenue""",
    },
]


def seed_support_knowledge_base():
    """Seed the support knowledge base with initial articles."""
    db = SessionLocal()
    try:
        # Check if already seeded
        existing = db.query(SupportArticle).count()
        if existing > 0:
            print(f"Knowledge base already seeded ({existing} articles). Skipping.")
            return

        for article_data in ARTICLES:
            article = SupportArticle(
                title=article_data["title"],
                url=article_data["url"],
                content=article_data["content"],
                company_scope=None,  # Global articles
            )
            db.add(article)
            db.flush()

            # Create chunks from content (split by headings)
            sections = article_data["content"].split("\n## ")
            for i, section in enumerate(sections):
                if section.strip():
                    chunk = SupportChunk(
                        article_id=article.id,
                        content=section.strip(),
                        embedding=None,  # Populated by embedding pipeline
                        chunk_index=i,
                    )
                    db.add(chunk)

        db.commit()
        print(f"Seeded {len(ARTICLES)} articles with knowledge base content.")

    except Exception as e:
        db.rollback()
        print(f"Error seeding knowledge base: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed_support_knowledge_base()

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from .config import settings
from .core.logging import setup_logging, add_request_id
from .core.exceptions import http_exception_handler, validation_exception_handler
from .core.enterprise_security import rate_limit_check
from .database import create_tables
from .routers import health, auth, companies, tenders, audit, dashboard, pricing, suppliers, boq, compliance, rfqs, rfq, calendar, submission, ocr, scanner, analytics, assistant, awards, search, directory, logistics_intel, bid_decision, company_matching, risk, versions, price_memory, metrics, backup, providers, billing, support, pipeline, discovery, notifications

setup_logging()

app = FastAPI(
    title=settings.app_name,
    description="Namibia-Only AI Tender Intelligence, Pricing & Bid Management — Private Edition. Evidence-driven, audit-ready, NAD/Africa/Windhoek.",
    version="0.1.0",
)

# CORS — restrictive defaults (specific methods + headers only)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Requested-With"],
)

# Dynamic CORS for Vary header (ensures caches differentiate by origin)
@app.middleware("http")
async def vary_origin_middleware(request: Request, call_next):
    response = await call_next(request)
    if request.headers.get("origin"):
        response.headers["Vary"] = "Origin"
    return response

# Security headers middleware
@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response

# Rate limiting + Request ID middleware (enterprise §45)
@app.middleware("http")
async def enterprise_middleware(request: Request, call_next):
    # Skip rate limiting for health/docs
    if not request.url.path.startswith("/health") and not request.url.path.startswith("/docs") and not request.url.path.startswith("/openapi"):
        try:
            rate_limit_check(request)
        except Exception as e:
            from fastapi.responses import JSONResponse
            return JSONResponse(status_code=429, content={"detail": str(e.detail) if hasattr(e, 'detail') else "Rate limit exceeded"})
    return await add_request_id(request, call_next)

# Exception handlers
app.add_exception_handler(StarletteHTTPException, http_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)

# Routers
app.include_router(health.router, tags=["health"])
app.include_router(auth.router)
app.include_router(companies.router)
app.include_router(tenders.router)
app.include_router(audit.router)
app.include_router(dashboard.router)
app.include_router(pricing.router)
app.include_router(suppliers.router)
app.include_router(boq.router)
app.include_router(compliance.router)
app.include_router(rfqs.router)
app.include_router(rfq.router)
app.include_router(calendar.router)
app.include_router(submission.router)
app.include_router(ocr.router)
app.include_router(scanner.router)
app.include_router(analytics.router)
app.include_router(assistant.router)
app.include_router(assistant.legacy_router)
app.include_router(awards.router)
app.include_router(search.router)
app.include_router(directory.router)
app.include_router(logistics_intel.router)
app.include_router(bid_decision.router)
app.include_router(company_matching.router)
app.include_router(risk.router)
app.include_router(versions.router)
app.include_router(price_memory.router)
app.include_router(metrics.router)
app.include_router(backup.router)
app.include_router(providers.router)
app.include_router(billing.router)
app.include_router(support.router)
app.include_router(pipeline.router)
app.include_router(discovery.router)
app.include_router(notifications.router)

# Startup: create tables + seed if empty
@app.on_event("shutdown")
def on_shutdown():
    import logging
    logger = logging.getLogger("shutdown")
    try:
        from app.database import engine
        engine.dispose()
        logger.info("Database connections disposed")
    except Exception as e:
        logger.warning(f"Shutdown cleanup error: {e}")

@app.on_event("startup")
def on_startup():
    import logging
    logger = logging.getLogger("startup")
    try:
        create_tables()
    except Exception as e:
        logger.warning(f"create_tables failed: {e}")
    try:
        from app.database import SessionLocal
        from app.models.user import User
        db = SessionLocal()
        try:
            if db.query(User).count() == 0:
                import secrets as _secrets
                from app.core.security import hash_password
                from app.models.company import Company
                initial_password = _secrets.token_urlsafe(12)
                owner = User(
                    email="admin@tenderpro.local",
                    hashed_password=hash_password(initial_password),
                    full_name="MTS Owner",
                    role="owner",
                    force_password_change=True,
                )
                db.add(owner)
                db.commit()
                db.refresh(owner)
                logger.warning(f"SEEDED ADMIN — email: {owner.email} | temp password: {initial_password} | CHANGE ON FIRST LOGIN")
                company = Company(
                    owner_id=owner.id,
                    registered_name="MTS Investment CC",
                    trading_name="MTS TenderPro",
                    registration_number="CC/2020/01234",
                    company_type="Close Corporation",
                    physical_address="Windhoek, Khomas Region, Namibia",
                    contact_email="info@mts-tenderpro.na",
                    contact_phone="+264 61 123 456",
                    tin="1234567890",
                    vat_number="VAT 9876543",
                    vat_status="Registered",
                    industries="Supply, Construction, Services",
                )
                db.add(company)
                db.commit()
                logger.info("Seeded default company")
        finally:
            db.close()
    except Exception as e:
        logger.warning(f"Auto-seed failed: {e}")

@app.get("/")
def root():
    return {
        "app": settings.app_name,
        "version": "0.1.0",
        "env": settings.app_env,
        "scope": "Namibia Only — Private Edition",
        "currency": settings.currency,
        "timezone": settings.timezone,
        "docs": "/docs",
        "health": "/health",
        "ready": "/ready",
        "principle": "READ EVERYTHING. UNDERSTAND EVERYTHING. VERIFY EVERYTHING. PRICE EVERYTHING. FLAG WHAT IS UNKNOWN.",
    }

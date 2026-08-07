from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from .config import settings
from .core.logging import setup_logging, add_request_id
from .core.exceptions import http_exception_handler, validation_exception_handler
from .database import create_tables
from .routers import health, auth, companies, tenders, audit, dashboard, pricing, suppliers, boq, compliance, rfqs, calendar, submission, ocr, analytics, assistant, awards, search, directory, logistics_intel

setup_logging()

app = FastAPI(
    title=settings.app_name,
    description="Namibia-Only AI Tender Intelligence, Pricing & Bid Management — Private Edition. Evidence-driven, audit-ready, NAD/Africa/Windhoek.",
    version="0.1.0",
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Request ID middleware
@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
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
app.include_router(calendar.router)
app.include_router(submission.router)
app.include_router(ocr.router)
app.include_router(analytics.router)
app.include_router(assistant.router)
app.include_router(awards.router)
app.include_router(search.router)
app.include_router(directory.router)
app.include_router(logistics_intel.router)

# Startup: create tables (for dev without alembic yet)
@app.on_event("startup")
def on_startup():
    try:
        create_tables()
    except Exception as e:
        import logging
        logging.getLogger("startup").warning(f"create_tables failed: {e}")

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

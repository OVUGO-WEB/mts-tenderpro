from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from sqlalchemy.pool import NullPool
from .config import settings
import os

# Use NullPool for SQLite compat in dev without postgres; otherwise default pool
connect_args = {}
url = settings.database_url
if url.startswith("sqlite"):
    connect_args = {"check_same_thread": False}

engine = create_engine(url, poolclass=NullPool if url.startswith("sqlite") else None, connect_args=connect_args, echo=False)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

class Base(DeclarativeBase):
    pass

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def create_tables():
    # Import models to register
    from app.models import (  # noqa
        user, company, tender, document, audit, versions, providers, billing,
        support, pipeline, compliance, supplier, rfq, award, logistics, discovery,
    )
    from app.models import supplier, compliance, rfq, award, logistics  # noqa
    # Scanner captures are stored as tender.TenderDocument rows (document_type=SCANNED_CAPTURE)
    Base.metadata.create_all(bind=engine)

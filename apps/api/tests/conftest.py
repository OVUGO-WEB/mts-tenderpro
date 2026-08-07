import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database import get_db, Base
from app.config import settings

# Use in-memory SQLite for tests
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

@pytest.fixture(scope="function")
def db():
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)

@pytest.fixture(scope="function")
def client(db):
    def override_get_db():
        try:
            yield db
        finally:
            pass
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()

@pytest.fixture(scope="function")
def auth_headers(client):
    # Create owner user
    resp = client.post("/api/v1/auth/register", json={
        "email": "test@owner.na",
        "password": "Test123!@#",
        "full_name": "Test Owner"
    })
    # If already exists, login
    if resp.status_code == 403:
        resp = client.post("/api/v1/auth/login", json={
            "email": "admin@tenderpro.local",
            "password": "Admin123!"
        })
        if resp.status_code != 200:
            # Try test owner login
            resp = client.post("/api/v1/auth/login", json={
                "email": "test@owner.na",
                "password": "Test123!@#"
            })
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}

@pytest.fixture(scope="function")
def company_id(client, auth_headers):
    resp = client.post("/api/v1/companies", json={
        "registered_name": "Test Company CC",
        "trading_name": "TestCo",
        "registration_number": "CC/2024/TEST",
        "company_type": "Close Corporation",
        "physical_address": "Windhoek, Namibia",
        "contact_email": "test@test.na",
        "vat_number": "VAT123"
    }, headers=auth_headers)
    assert resp.status_code == 201
    return resp.json()["id"]

@pytest.fixture(scope="function")
def tender_id(client, auth_headers, company_id):
    resp = client.post("/api/v1/tenders", json={
        "tender_number": "TEST-2026-001",
        "title": "Test Tender for Audit",
        "procuring_entity": "Ministry of Test",
        "closing_date": "2026-12-31",
        "closing_time": "12:00",
        "estimated_value": 100000,
        "source": "Test Source",
        "company_id": company_id
    }, headers=auth_headers)
    assert resp.status_code == 201
    return resp.json()["id"]

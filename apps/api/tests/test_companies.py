import uuid

def test_create_company(client, auth_headers):
    resp = client.post("/api/v1/companies", json={
        "registered_name": f"Audit Company {uuid.uuid4().hex[:6]}",
        "trading_name": "AuditCo",
        "registration_number": "CC/2024/AUDIT",
        "company_type": "Close Corporation",
        "physical_address": "Windhoek, Namibia",
        "contact_email": "audit@test.na",
        "contact_phone": "+264811234567",
        "tin": "TIN123",
        "vat_number": "VAT123",
        "bank_name": "Bank Windhoek",
        "bank_account_number": "1234567890"
    }, headers=auth_headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["registered_name"].startswith("Audit Company")
    assert data["is_active"] == True
    # Banking should be encrypted — not returned as plain
    assert "bank_account_number" not in data or data.get("bank_account_number") is None

def test_company_isolation(client, auth_headers):
    # Create company for owner
    resp1 = client.post("/api/v1/companies", json={
        "registered_name": f"Isolation Test {uuid.uuid4().hex[:6]}",
        "company_type": "Pty Ltd"
    }, headers=auth_headers)
    assert resp1.status_code == 201
    cid = resp1.json()["id"]
    # Fetch it — should succeed
    resp2 = client.get(f"/api/v1/companies/{cid}", headers=auth_headers)
    assert resp2.status_code == 200
    # Fetch without auth — should fail
    resp3 = client.get(f"/api/v1/companies/{cid}")
    assert resp3.status_code == 401

def test_list_companies(client, auth_headers, company_id):
    resp = client.get("/api/v1/companies", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["total"] >= 1
    assert len(resp.json()["items"]) >= 1

def test_update_company(client, auth_headers, company_id):
    resp = client.put(f"/api/v1/companies/{company_id}", json={
        "registered_name": "Updated Company CC",
        "trading_name": "UpdatedCo",
        "physical_address": "Updated Address Windhoek"
    }, headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["registered_name"] == "Updated Company CC"

def test_company_validation(client, auth_headers):
    # Missing registered_name should fail 422
    resp = client.post("/api/v1/companies", json={
        "trading_name": "No Name"
    }, headers=auth_headers)
    assert resp.status_code == 422

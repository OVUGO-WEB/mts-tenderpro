import uuid

def test_create_tender(client, auth_headers, company_id):
    resp = client.post("/api/v1/tenders", json={
        "tender_number": f"TND-TEST-{uuid.uuid4().hex[:6]}",
        "title": "Supply of Test Equipment",
        "procuring_entity": "Ministry of Test",
        "closing_date": "2026-12-31",
        "closing_time": "12:00",
        "estimated_value": 150000,
        "source": "CPBN",
        "company_id": company_id
    }, headers=auth_headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["tender_number"].startswith("TND-TEST-")
    assert data["status"] == "DISCOVERED"
    assert data["currency"] == "NAD"

def test_tender_workflow(client, auth_headers, tender_id):
    # Test 16-state workflow — allow backward per §34
    for status in ["SCREENING", "REVIEWING", "BID_NO_BID", "PRICING", "COMPLIANCE", "READY", "DISCOVERED"]:
        resp = client.put(f"/api/v1/tenders/{tender_id}", json={"status": status}, headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["status"] == status

def test_tender_invalid_status(client, auth_headers, tender_id):
    resp = client.put(f"/api/v1/tenders/{tender_id}", json={"status": "INVALID_STATUS"}, headers=auth_headers)
    assert resp.status_code == 400

def test_list_tenders(client, auth_headers, tender_id):
    resp = client.get("/api/v1/tenders", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["total"] >= 1

def test_tender_company_isolation(client, auth_headers):
    # Tender with non-owned company should fail
    fake_uuid = str(uuid.uuid4())
    resp = client.post("/api/v1/tenders", json={
        "tender_number": f"TND-FAKE-{uuid.uuid4().hex[:6]}",
        "title": "Fake Company Tender",
        "company_id": fake_uuid
    }, headers=auth_headers)
    assert resp.status_code == 400

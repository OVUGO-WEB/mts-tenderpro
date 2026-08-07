import uuid

def test_compliance_auto_seeds(client, auth_headers, tender_id):
    resp = client.get(f"/api/v1/tenders/{tender_id}/compliance", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    # Should auto-seed 7 default Namibian requirements
    assert data["total"] == 7
    assert any(r["requirement"] == "Tax Clearance Certificate" for r in data["requirements"])
    assert "summary" in data
    assert data["summary"]["MISSING"] >= 1  # No certs yet, so missing

def test_compliance_summary(client, auth_headers, tender_id):
    resp = client.get(f"/api/v1/tenders/{tender_id}/compliance", headers=auth_headers)
    data = resp.json()
    # All should be MISSING or REVIEW_REQUIRED initially
    assert data["summary"]["PASS"] == 0
    assert data["total"] == 7

def test_add_custom_requirement(client, auth_headers, tender_id):
    # First ensure seeded requirements exist
    resp0 = client.get(f"/api/v1/tenders/{tender_id}/compliance", headers=auth_headers)
    initial_total = resp0.json()["total"]
    assert initial_total == 7
    resp = client.post(f"/api/v1/tenders/{tender_id}/compliance/requirements", json={
        "requirement": "Custom Test Requirement",
        "description": "For audit test",
        "mandatory": False
    }, headers=auth_headers)
    assert resp.status_code == 201
    # Now total should be 8
    resp2 = client.get(f"/api/v1/tenders/{tender_id}/compliance", headers=auth_headers)
    assert resp2.json()["total"] == 8

def test_expiring_docs(client, auth_headers):
    resp = client.get("/api/v1/compliance/expiring", headers=auth_headers)
    assert resp.status_code == 200
    assert "items" in resp.json()
    assert "total" in resp.json()

def test_compliance_requires_auth(client, tender_id):
    resp = client.get(f"/api/v1/tenders/{tender_id}/compliance")
    assert resp.status_code == 401

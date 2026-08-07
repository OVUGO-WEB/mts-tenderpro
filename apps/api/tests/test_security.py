import uuid
import io

def test_company_isolation_enforced(client, auth_headers):
    # Create company
    resp = client.post("/api/v1/companies", json={
        "registered_name": f"Security Test {uuid.uuid4().hex[:6]}"
    }, headers=auth_headers)
    cid = resp.json()["id"]
    # Try to fetch without auth — should be 401
    resp2 = client.get(f"/api/v1/companies/{cid}")
    assert resp2.status_code == 401
    # With auth — should succeed
    resp3 = client.get(f"/api/v1/companies/{cid}", headers=auth_headers)
    assert resp3.status_code == 200

def test_tender_isolation(client, auth_headers, tender_id):
    # Without auth — should be 401
    resp = client.get(f"/api/v1/tenders/{tender_id}")
    assert resp.status_code == 401
    # With auth — should be 200
    resp2 = client.get(f"/api/v1/tenders/{tender_id}", headers=auth_headers)
    assert resp2.status_code == 200

def test_boq_totals_never_trust_ocr(client, auth_headers, tender_id):
    # Create BoQ with qty 10 price 100 → total must be 1000, not whatever OCR says
    resp = client.post(f"/api/v1/tenders/{tender_id}/boq", json={
        "item_number": "SEC-1",
        "description": "Security Test",
        "quantity": 10,
        "unit_price": 100
    }, headers=auth_headers)
    assert resp.json()["total_price"] == 1000.0
    # Even if we try to inject wrong total via API, it should be recalculated
    # (Our API doesn't accept total_price on create, so it can't be injected — good)

def test_never_invent_prices(client, auth_headers, tender_id):
    # Unpriced item should be flagged PRICE NOT VERIFIED (UNPRICED status)
    resp = client.post(f"/api/v1/tenders/{tender_id}/boq", json={
        "item_number": "SEC-2",
        "description": "Unpriced Item",
        "quantity": 5
        # No price
    }, headers=auth_headers)
    assert resp.json()["status"] == "UNPRICED"
    assert resp.json()["total_price"] is None

def test_file_validation_rejects_exe(client, auth_headers, tender_id):
    fake_exe = b"MZ" + b"\x00" * 100
    resp = client.post(
        f"/api/v1/tenders/{tender_id}/documents",
        files={"file": ("evil.exe", io.BytesIO(fake_exe), "application/x-msdownload")},
        headers=auth_headers
    )
    assert resp.status_code == 400

def test_hash_dedup_prevents_duplicate(client, auth_headers, tender_id):
    content = b"%PDF-1.4 dedup security test unique" + uuid.uuid4().hex.encode()
    resp1 = client.post(
        f"/api/v1/tenders/{tender_id}/documents",
        files={"file": ("a.pdf", io.BytesIO(content), "application/pdf")},
        headers=auth_headers
    )
    assert resp1.status_code == 201
    resp2 = client.post(
        f"/api/v1/tenders/{tender_id}/documents",
        files={"file": ("b.pdf", io.BytesIO(content), "application/pdf")},
        headers=auth_headers
    )
    assert resp2.status_code == 409

def test_audit_trail(client, auth_headers, tender_id):
    # Do an action that should be audited
    resp = client.put(f"/api/v1/tenders/{tender_id}", json={"status": "SCREENING"}, headers=auth_headers)
    assert resp.status_code == 200
    # Check audit log
    resp2 = client.get("/api/v1/audit", headers=auth_headers)
    assert resp2.status_code == 200
    assert resp2.json()["total"] >= 1
    assert any(a["action"] == "TENDER_STATUS_CHANGED" for a in resp2.json()["items"])

def test_submission_audit_blocks_ready(client, auth_headers, tender_id):
    # Tender with missing compliance should not be markable as READY
    resp = client.get(f"/api/v1/tenders/{tender_id}/submission-audit", headers=auth_headers)
    assert resp.status_code == 200
    # Initially should be NOT_READY due to missing docs/compliance
    assert resp.json()["audit_status"] == "NOT_READY"
    assert len(resp.json()["errors"]) > 0
    # Try to force READY — should be blocked 400
    resp2 = client.post(f"/api/v1/tenders/{tender_id}/readiness", headers=auth_headers)
    assert resp2.status_code == 400

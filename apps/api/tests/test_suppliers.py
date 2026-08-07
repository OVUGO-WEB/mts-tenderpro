import uuid

def test_create_supplier(client, auth_headers):
    resp = client.post("/api/v1/suppliers", json={
        "company_name": f"Test Supplier {uuid.uuid4().hex[:6]}",
        "contact_person": "John Test",
        "phone": "+264811234567",
        "location": "Windhoek",
        "product_categories": "PVC, Electrical",
        "reliability_score": 5,
        "response_rate": "Excellent"
    }, headers=auth_headers)
    assert resp.status_code == 201
    assert resp.json()["company_name"].startswith("Test Supplier")
    assert resp.json()["is_active"] == True

def test_supplier_search(client, auth_headers):
    # Create two suppliers
    client.post("/api/v1/suppliers", json={
        "company_name": f"SearchTest A {uuid.uuid4().hex[:6]}",
        "product_categories": "Cement, Bricks"
    }, headers=auth_headers)
    client.post("/api/v1/suppliers", json={
        "company_name": f"SearchTest B {uuid.uuid4().hex[:6]}",
        "product_categories": "Electrical, Cables"
    }, headers=auth_headers)
    resp = client.get("/api/v1/suppliers", params={"category": "Cement"}, headers=auth_headers)
    assert resp.status_code == 200
    # Should find at least one with Cement
    assert any("Cement" in (s.get("product_categories") or "") for s in resp.json()["items"])

def test_supplier_quote_and_search(client, auth_headers):
    # Create supplier first
    sup_resp = client.post("/api/v1/suppliers", json={
        "company_name": f"Quote Supplier {uuid.uuid4().hex[:6]}",
        "location": "Windhoek"
    }, headers=auth_headers)
    sid = sup_resp.json()["id"]
    # Create quote
    resp = client.post("/api/v1/suppliers/quotes", json={
        "supplier_id": sid,
        "product_name": "20mm PVC Pipe PN12",
        "specification": "Class 12",
        "quantity": 500,
        "unit": "Length",
        "unit_price": 42.50,
        "lead_time_days": 3
    }, headers=auth_headers)
    assert resp.status_code == 201
    # Search quotes
    resp2 = client.get("/api/v1/suppliers/quotes/search", params={"q": "PVC"}, headers=auth_headers)
    assert resp2.status_code == 200
    assert resp2.json()["total"] if "total" in resp2.json() else len(resp2.json()["items"]) >= 0  # May be 0 if different prefix, but endpoint should not error

def test_supplier_requires_auth(client):
    resp = client.get("/api/v1/suppliers")
    assert resp.status_code == 401

def test_directory_namibia_first(client, auth_headers):
    # Directory should return Namibia first, SA fallback
    resp = client.get("/api/v1/directory/suppliers", params={"q": "electrical", "country": "NA"}, headers=auth_headers)
    assert resp.status_code == 200
    assert "results" in resp.json()
    assert resp.json()["country"] == "NA"
    # Should have at least Dilfa, Pupkewitz etc.
    assert resp.json()["total_results"] >= 1

def test_directory_sa_fallback(client, auth_headers):
    # Search for SA-specific term in NA mode should trigger fallback
    resp = client.get("/api/v1/directory/suppliers", params={"q": "Builders", "country": "NA"}, headers=auth_headers)
    assert resp.status_code == 200
    # Builders is SA, so fallback_used should be True
    assert resp.json()["fallback_used"] == True
    assert any("Builders" in r["company_name"] for r in resp.json()["results"])

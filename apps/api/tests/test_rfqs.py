import uuid

def create_supplier_for_rfq(client, auth_headers):
    resp = client.post("/api/v1/suppliers", json={
        "company_name": f"RFQ Supplier {uuid.uuid4().hex[:6]}",
        "location": "Windhoek",
        "product_categories": "Test"
    }, headers=auth_headers)
    assert resp.status_code == 201
    return resp.json()["id"]

def test_create_rfq(client, auth_headers, tender_id):
    sid = create_supplier_for_rfq(client, auth_headers)
    # Ensure BoQ exists for RFQ
    boq_resp = client.post(f"/api/v1/tenders/{tender_id}/boq", json={
        "item_number": "RFQ-1",
        "description": "RFQ Test Item",
        "quantity": 10,
        "unit_price": 100
    }, headers=auth_headers)
    boq_id = boq_resp.json()["id"]
    resp = client.post("/api/v1/rfqs", json={
        "supplier_id": sid,
        "tender_id": tender_id,
        "boq_item_ids": [boq_id],
        "quote_deadline": "2026-12-31",
        "vat_required": True
    }, headers=auth_headers)
    assert resp.status_code == 201
    assert resp.json()["rfq_number"].startswith("RFQ-")
    assert resp.json()["status"] == "DRAFT"

def test_rfq_send_generates_messages(client, auth_headers, tender_id):
    sid = create_supplier_for_rfq(client, auth_headers)
    resp = client.post("/api/v1/rfqs", json={
        "supplier_id": sid,
        "tender_id": tender_id,
        "boq_item_ids": []
    }, headers=auth_headers)
    rfq_id = resp.json()["id"]
    resp2 = client.post(f"/api/v1/rfqs/{rfq_id}/send", headers=auth_headers)
    assert resp2.status_code == 200
    assert "whatsapp_message" in resp2.json()
    assert "email_draft" in resp2.json()
    assert resp2.json()["status"] == "SENT"

def test_rfq_quote_update_marks_replied(client, auth_headers, tender_id):
    sid = create_supplier_for_rfq(client, auth_headers)
    boq_resp = client.post(f"/api/v1/tenders/{tender_id}/boq", json={
        "item_number": "RFQ-2",
        "description": "Quote Update Test",
        "quantity": 5,
        "unit_price": 50
    }, headers=auth_headers)
    boq_id = boq_resp.json()["id"]
    rfq_resp = client.post("/api/v1/rfqs", json={
        "supplier_id": sid,
        "tender_id": tender_id,
        "boq_item_ids": [boq_id]
    }, headers=auth_headers)
    rfq_id = rfq_resp.json()["id"]
    # Get RFQ details to find item id
    detail = client.get(f"/api/v1/rfqs/{rfq_id}", headers=auth_headers)
    item_id = detail.json()["items"][0]["id"]
    # Update quote
    resp = client.put(f"/api/v1/rfqs/{rfq_id}/items/{item_id}", json={
        "quoted_price": 45.50,
        "quoted_lead_time": 3
    }, headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["is_quoted"] == True
    assert resp.json()["rfq_status"] == "REPLIED"

def test_rfq_requires_auth(client, tender_id):
    resp = client.get("/api/v1/rfqs")
    assert resp.status_code == 401

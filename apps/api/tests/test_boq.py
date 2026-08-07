import uuid

def test_create_boq_item(client, auth_headers, tender_id):
    resp = client.post(f"/api/v1/tenders/{tender_id}/boq", json={
        "item_number": "14",
        "description": "20mm PVC Pipe Class 12",
        "specification": "PN12",
        "unit": "Length",
        "quantity": 500,
        "unit_price": 42.50
    }, headers=auth_headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["item_number"] == "14"
    assert data["total_price"] == 21250.0  # 500 * 42.50 deterministic
    assert data["status"] == "PRICED"

def test_boq_totals_deterministic(client, auth_headers, tender_id):
    # Create first item
    resp = client.post(f"/api/v1/tenders/{tender_id}/boq", json={
        "item_number": "14",
        "description": "Pipe 20mm",
        "unit": "Length",
        "quantity": 500,
        "unit_price": 42.50
    }, headers=auth_headers)
    assert resp.status_code == 201
    assert resp.json()["total_price"] == 21250.0
    # Create second item and verify Qty*Price = Total (never trust OCR)
    resp = client.post(f"/api/v1/tenders/{tender_id}/boq", json={
        "item_number": "15",
        "description": "Elbow 20mm",
        "unit": "Each",
        "quantity": 100,
        "unit_price": 12.50
    }, headers=auth_headers)
    assert resp.status_code == 201
    assert resp.json()["total_price"] == 1250.0

    # List and check subtotal
    resp2 = client.get(f"/api/v1/tenders/{tender_id}/boq", headers=auth_headers)
    assert resp2.status_code == 200
    data = resp2.json()
    # subtotal should be sum of all items
    assert data["total"] >= 2
    assert data["subtotal_excl"] >= 21250.0 + 1250.0

def test_boq_unpriced_flag(client, auth_headers, tender_id):
    resp = client.post(f"/api/v1/tenders/{tender_id}/boq", json={
        "item_number": "16",
        "description": "Valve — PRICE NOT VERIFIED",
        "unit": "Each",
        "quantity": 50
        # No unit_price
    }, headers=auth_headers)
    assert resp.status_code == 201
    assert resp.json()["status"] == "UNPRICED"
    assert resp.json()["total_price"] is None

def test_boq_update_recalculates(client, auth_headers, tender_id):
    # Create
    resp = client.post(f"/api/v1/tenders/{tender_id}/boq", json={
        "item_number": "17",
        "description": "Update Test",
        "quantity": 10,
        "unit_price": 100
    }, headers=auth_headers)
    iid = resp.json()["id"]
    assert resp.json()["total_price"] == 1000.0
    # Update price
    resp2 = client.put(f"/api/v1/tenders/{tender_id}/boq/{iid}", json={
        "unit_price": 150
    }, headers=auth_headers)
    assert resp2.status_code == 200
    assert resp2.json()["total_price"] == 1500.0  # Recalculated

def test_bulk_boq(client, auth_headers, tender_id):
    resp = client.post(f"/api/v1/tenders/{tender_id}/boq/bulk", json=[
        {"item_number": "20", "description": "Bulk 1", "quantity": 10, "unit_price": 10},
        {"item_number": "21", "description": "Bulk 2", "quantity": 20, "unit_price": 20},
        {"item_number": "22", "description": "Bulk 3 — Unpriced", "quantity": 5}
    ], headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["created"] == 3

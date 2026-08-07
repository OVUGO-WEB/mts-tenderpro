import uuid

def test_landed_cost_example(client, auth_headers):
    # Spec example: 100k +18k+7.5k+4.5k+6k+3k+2.5k+1.5k+5k =148k
    resp = client.post("/api/v1/logistics/landed/calculate", json={
        "base_supplier_cost": 100000,
        "transport": 18000,
        "fuel": 7500,
        "border": 4500,
        "import_cost": 6000,
        "handling": 2500,
        "accommodation": 3000,
        "insurance": 1500,
        "risk_reserve": 5000
    }, headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["true_landed_cost"] == 148000.0

def test_fuel_calculation(client, auth_headers):
    # Round-trip 1500km one-way =3000km ÷8 km/L ×22.50 = 8437.5 + detour 5% = ~8859
    resp = client.post("/api/v1/logistics/fuel/calculate", json={
        "distance_one_way_km": 1500,
        "consumption_km_l": 8,
        "fuel_price_per_l": 22.5,
        "round_trip": True,
        "detour_percent": 5,
        "idle_extra_l": 5
    }, headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["cost"] > 8000
    assert "litres" in resp.json()

def test_currency_conversion(client, auth_headers):
    # ZAR->NAD 1:1 peg
    resp = client.post("/api/v1/logistics/currency/convert", json={
        "amount": 250000,
        "base": "ZAR",
        "target": "NAD"
    }, headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["converted"] == 250000.0
    assert resp.json()["rate"] == 1.0

def test_currency_rate_unavailable(client, auth_headers):
    resp = client.post("/api/v1/logistics/currency/convert", json={
        "amount": 100,
        "base": "XYZ",
        "target": "NAD"
    }, headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["converted"] is None
    assert "Rate unavailable" in resp.json()["error"]

def test_risk_score(client, auth_headers):
    resp = client.post("/api/v1/logistics/risk-score", json={
        "cross_border_dependency": True,
        "supplier_concentration_percent": 78,
        "currency_exposure_percent": 62,
        "lead_time_days": 14,
        "distance_km": 1500,
        "limited_alternatives": True,
        "import_charges_uncertain": True,
        "deadline_days_contingency": 6
    }, headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["level"] in ["HIGH", "CRITICAL"]
    assert resp.json()["score"] >= 50

def test_dependency_analysis(client, auth_headers):
    resp = client.post("/api/v1/logistics/dependency", json={
        "local_cost": 38000,
        "sa_cost": 62000,
        "supplier_concentration": 78,
        "currency_exposure": 62,
        "cross_border_exposure": 72
    }, headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["sa_percent"] == 62.0
    assert resp.json()["local_sourcing_percent"] == 38.0
    assert "BID WITH LOGISTICS" in resp.json()["recommendation"]

def test_scenario_compare(client, auth_headers):
    resp = client.post("/api/v1/logistics/scenarios/compare", json={
        "scenarios": [
            {"name": "SA", "supplier_cost": 250000, "transport": 22000, "import_cost": 15000, "risk_level": "HIGH"},
            {"name": "Namibia", "supplier_cost": 295000, "transport": 5000, "import_cost": 0, "risk_level": "LOW"}
        ]
    }, headers=auth_headers)
    assert resp.status_code == 200
    # Namibia should be recommended (lower risk-adjusted)
    assert resp.json()["recommended"]["name"] == "Namibia"

def test_boq_landed_cost(client, auth_headers, tender_id):
    # Create BoQ
    boq_resp = client.post(f"/api/v1/tenders/{tender_id}/boq", json={
        "item_number": "LOG-1",
        "description": "Logistics Test Pipe",
        "quantity": 500,
        "unit_price": 100
    }, headers=auth_headers)
    boq_id = boq_resp.json()["id"]
    # Store landed
    resp = client.post("/api/v1/logistics/boq/landed", json={
        "boq_item_id": boq_id,
        "base_supplier_cost": 50000,
        "base_currency": "NAD",
        "transport": 5000,
        "fuel": 1000
    }, headers=auth_headers)
    assert resp.status_code == 201
    assert resp.json()["true_landed_cost"] == 56000.0
    # Fetch
    resp2 = client.get(f"/api/v1/logistics/boq/{boq_id}/landed", headers=auth_headers)
    assert resp2.status_code == 200
    assert resp2.json()["true_landed_cost"] == 56000.0

def test_tender_logistics_summary(client, auth_headers, tender_id):
    resp = client.get(f"/api/v1/logistics/tender/{tender_id}/summary", headers=auth_headers)
    assert resp.status_code == 200
    assert "landed_cost" in resp.json()
    assert "risk" in resp.json()
    assert "dependency" in resp.json()

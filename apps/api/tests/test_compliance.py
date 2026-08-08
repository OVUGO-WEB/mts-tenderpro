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

def test_manual_compliance_confirm(client, auth_headers, tender_id):
    # Get requirements first
    resp = client.get(f"/api/v1/tenders/{tender_id}/compliance", headers=auth_headers)
    data = resp.json()
    assert data["total"] > 0

    req_id = data["requirements"][0]["id"]

    # Manually confirm the requirement
    confirm_resp = client.post(
        f"/api/v1/tenders/{tender_id}/compliance/{req_id}/confirm",
        json={"notes": "Manually verified by operator"},
        headers=auth_headers
    )
    assert confirm_resp.status_code == 200
    confirm_data = confirm_resp.json()
    assert confirm_data["status"] == "MANUALLY_CONFIRMED"
    assert confirm_data["notes"] == "Manually verified by operator"
    assert "confirmed_by" in confirm_data
    assert "confirmed_at" in confirm_data

def test_manual_confirm_persists(client, auth_headers, tender_id):
    # Get requirements
    resp = client.get(f"/api/v1/tenders/{tender_id}/compliance", headers=auth_headers)
    req_id = resp.json()["requirements"][0]["id"]

    # Confirm it
    client.post(
        f"/api/v1/tenders/{tender_id}/compliance/{req_id}/confirm",
        json={"notes": "Confirmed"},
        headers=auth_headers
    )

    # Re-evaluate — status should NOT change from MANUALLY_CONFIRMED
    re_eval = client.post(f"/api/v1/tenders/{tender_id}/compliance/evaluate", headers=auth_headers)
    data = re_eval.json()
    confirmed_req = next(r for r in data["requirements"] if r["id"] == req_id)
    assert confirmed_req["status"] == "MANUALLY_CONFIRMED"

    # Summary should include MANUALLY_CONFIRMED count
    assert data["summary"]["MANUALLY_CONFIRMED"] >= 1

def test_manual_confirm_requires_auth(client, tender_id):
    resp = client.post(
        f"/api/v1/tenders/{tender_id}/compliance/{uuid.uuid4()}/confirm",
        json={"notes": "test"}
    )
    assert resp.status_code == 401

def test_manual_confirm_nonexistent_tender(client, auth_headers):
    fake_id = str(uuid.uuid4())
    resp = client.post(
        f"/api/v1/tenders/{fake_id}/compliance/{uuid.uuid4()}/confirm",
        json={"notes": "test"},
        headers=auth_headers
    )
    assert resp.status_code == 404

def test_analysis_report(client, auth_headers, tender_id):
    resp = client.get(f"/api/v1/tenders/{tender_id}/compliance/analysis-report", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["tender_id"] == tender_id
    assert "generated_at" in data
    assert "compliance" in data
    assert "documents" in data
    assert "suppliers" in data
    assert "pricing" in data
    assert "action_items" in data
    assert "deadlines" in data
    assert "risks" in data
    assert "summary" in data["compliance"]

def test_analysis_report_requires_auth(client, tender_id):
    resp = client.get(f"/api/v1/tenders/{tender_id}/compliance/analysis-report")
    assert resp.status_code == 401

def test_analysis_report_nonexistent_tender(client, auth_headers):
    fake_id = str(uuid.uuid4())
    resp = client.get(f"/api/v1/tenders/{fake_id}/compliance/analysis-report", headers=auth_headers)
    assert resp.status_code == 404

def test_analysis_report_deadlines(client, auth_headers, tender_id):
    # Tender has closing_date set in fixture
    resp = client.get(f"/api/v1/tenders/{tender_id}/compliance/analysis-report", headers=auth_headers)
    data = resp.json()
    assert len(data["deadlines"]) >= 1
    closing = next(d for d in data["deadlines"] if d["event"] == "Closing Date")
    assert "date" in closing
    assert "days_remaining" in closing

def test_analysis_report_action_items(client, auth_headers, tender_id):
    # With no documents and missing compliance, should have action items
    resp = client.get(f"/api/v1/tenders/{tender_id}/compliance/analysis-report", headers=auth_headers)
    data = resp.json()
    assert len(data["action_items"]) > 0
    priorities = [a["priority"] for a in data["action_items"]]
    assert "HIGH" in priorities or "MEDIUM" in priorities

def test_compliance_summary_includes_manually_confirmed(client, auth_headers, tender_id):
    resp = client.get(f"/api/v1/tenders/{tender_id}/compliance", headers=auth_headers)
    data = resp.json()
    assert "MANUALLY_CONFIRMED" in data["summary"]
    assert isinstance(data["summary"]["MANUALLY_CONFIRMED"], int)

def test_document_intelligence_service():
    from app.services.document_intelligence import analyze_document, COMPLIANCE_PATTERNS
    # Verify compliance patterns are defined
    assert len(COMPLIANCE_PATTERNS) >= 5
    req_names = [p[0] for p in COMPLIANCE_PATTERNS]
    assert "Tax Clearance Certificate" in req_names
    assert "VAT Certificate" in req_names
    assert "Company Registration (BIPA)" in req_names

def test_document_intelligence_compliance_patterns():
    from app.services.document_intelligence import COMPLIANCE_PATTERNS
    # Each pattern should have at least one keyword
    for req_name, patterns in COMPLIANCE_PATTERNS:
        assert len(patterns) > 0, f"{req_name} has no patterns"

def test_document_intelligence_extract_compliance():
    from app.services.document_intelligence import _extract_compliance
    text = """
    This tender requires tax clearance certificate from all bidders.
    VAT registration must be submitted. Company registration with BIPA is required.
    Social security good standing certificate needed. Bank confirmation letter required.
    """
    findings = _extract_compliance(text.lower(), text)
    assert len(findings) >= 3
    found_reqs = [f.requirement for f in findings]
    assert "Tax Clearance Certificate" in found_reqs
    assert "VAT Certificate" in found_reqs

def test_document_intelligence_extract_suppliers():
    from app.services.document_intelligence import _extract_suppliers
    text = """
    Supplier: ABC Trading Ltd, contact: john@abctrading.na, phone: +264 61 234 567
    Another supplier: XYZ Close Corporation, email xyz@namib.com
    """
    findings = _extract_suppliers(text)
    assert len(findings) >= 1
    names = [f.name for f in findings]
    assert any("Ltd" in name or "CC" in name or "Corporation" in name for name in names)

def test_document_intelligence_extract_dates():
    from app.services.document_intelligence import _extract_dates
    text = """
    Closing Date: 2026-12-31
    Site Visit: 2026-08-15
    Clarification Deadline: 2026-08-20
    """
    findings = _extract_dates(text)
    assert len(findings) >= 1
    events = [f.event for f in findings]
    assert "Closing Date" in events or "Site Visit" in events

def test_document_intelligence_extract_pricing():
    from app.services.document_intelligence import _extract_pricing
    text = """
    Item 1: Supply of materials - NAD 15,000.00
    Item 2: Installation services - NAD 8,500.50
    Total: NAD 23,500.50
    """
    findings = _extract_pricing(text)
    assert len(findings) >= 1
    totals = [f.total for f in findings if f.total]
    assert len(totals) >= 1

def test_document_intelligence_generate_actions():
    from app.services.document_intelligence import _generate_actions, DocumentAnalysis
    analysis = DocumentAnalysis(
        document_id="test",
        document_filename="test.pdf",
        compliance_findings=[],
        supplier_findings=[],
        pricing_findings=[],
        date_findings=[],
    )
    actions = _generate_actions(analysis)
    assert len(actions) > 0
    assert any("Upload" in a for a in actions)

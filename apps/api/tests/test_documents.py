import io
import uuid

def test_upload_document(client, auth_headers, tender_id):
    # Create a fake PDF
    fake_pdf = b"%PDF-1.4 fake tender document for testing"
    resp = client.post(
        f"/api/v1/tenders/{tender_id}/documents",
        files={"file": ("test.pdf", io.BytesIO(fake_pdf), "application/pdf")},
        headers=auth_headers
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["filename"] == "test.pdf"
    assert data["mime_type"] == "application/pdf"
    assert "hash" in data
    assert data["ocr_status"] == "PENDING"

def test_upload_duplicate_rejected(client, auth_headers, tender_id):
    fake_pdf = b"%PDF-1.4 duplicate test same content"
    # First upload
    resp1 = client.post(
        f"/api/v1/tenders/{tender_id}/documents",
        files={"file": ("dup.pdf", io.BytesIO(fake_pdf), "application/pdf")},
        headers=auth_headers
    )
    assert resp1.status_code == 201
    # Second upload same hash should be 409
    resp2 = client.post(
        f"/api/v1/tenders/{tender_id}/documents",
        files={"file": ("dup.pdf", io.BytesIO(fake_pdf), "application/pdf")},
        headers=auth_headers
    )
    assert resp2.status_code == 409
    assert "Duplicate" in resp2.json()["detail"]

def test_upload_invalid_mime(client, auth_headers, tender_id):
    fake_exe = b"MZ fake exe"
    resp = client.post(
        f"/api/v1/tenders/{tender_id}/documents",
        files={"file": ("malware.exe", io.BytesIO(fake_exe), "application/x-msdownload")},
        headers=auth_headers
    )
    assert resp.status_code == 400

def test_list_documents(client, auth_headers, tender_id):
    # Upload one first
    fake_pdf = b"%PDF-1.4 list test"
    client.post(
        f"/api/v1/tenders/{tender_id}/documents",
        files={"file": ("list.pdf", io.BytesIO(fake_pdf), "application/pdf")},
        headers=auth_headers
    )
    resp = client.get(f"/api/v1/tenders/{tender_id}/documents", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["total"] >= 1

def test_upload_requires_auth(client, tender_id):
    fake_pdf = b"%PDF-1.4 no auth"
    resp = client.post(
        f"/api/v1/tenders/{tender_id}/documents",
        files={"file": ("noauth.pdf", io.BytesIO(fake_pdf), "application/pdf")}
    )
    assert resp.status_code == 401

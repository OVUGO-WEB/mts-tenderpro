"""Tests for the RFQ package system (models, XLSX, email, parsing, API)."""
import csv
import io
import json
import uuid
from datetime import datetime, timedelta

import pytest
from openpyxl import Workbook, load_workbook

from app.models.pipeline import BoqSupplierMatch, Quote
from app.models.rfq import (
    RFQ,
    RFQItem,
    RFQMessage,
    RFQRecipient,
    RFQResponse,
)
from app.models.supplier import SupplierQuote
from app.services.rfq_package import (
    FIRST_DATA_ROW,
    INSTRUCTIONS_SHEET,
    META_SHEET,
    QUOTE_HEADERS,
    QUOTE_SHEET,
    _to_bool,
    _to_float,
    build_supplier_xlsx,
    generate_email_template,
    generate_rfq_package,
    parse_rfq_response,
    xlsx_filename,
)

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------

def _mk_supplier(client, auth_headers, name=None, email="quotes@supplier.na", categories="cement bricks steel"):
    resp = client.post("/api/v1/suppliers", json={
        "company_name": name or f"Pkg Supplier {uuid.uuid4().hex[:6]}",
        "email": email,
        "location": "Windhoek",
        "product_categories": categories,
    }, headers=auth_headers)
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def _mk_boq(client, auth_headers, tender_id, item_number, description, qty=10, unit="EA"):
    resp = client.post(f"/api/v1/tenders/{tender_id}/boq", json={
        "item_number": item_number,
        "description": description,
        "quantity": qty,
        "unit": unit,
    }, headers=auth_headers)
    assert resp.status_code in (200, 201), resp.text
    return resp.json()["id"]


@pytest.fixture
def package(client, auth_headers, tender_id):
    """A generated RFQ package with one supplier and two BoQ lines."""
    supplier_id = _mk_supplier(client, auth_headers)
    _mk_boq(client, auth_headers, tender_id, "1.1", "Cement 42.5N 50kg bag", 100, "BAG")
    _mk_boq(client, auth_headers, tender_id, "1.2", "Steel rebar Y12 6m", 40, "EA")
    resp = client.post(f"/api/v1/tenders/{tender_id}/rfqs/generate", json={}, headers=auth_headers)
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return {
        "tender_id": tender_id,
        "supplier_id": supplier_id,
        "rfq_id": data["id"],
        "ref": data["ref"],
        "recipient_id": data["recipients"][0]["id"],
    }


def _sample_lines(n=3):
    return [
        {
            "line_id": str(uuid.uuid4()),
            "line_code": f"1.{i}",
            "description": f"Test item {i}",
            "spec": f"Spec {i}",
            "uom": "EA",
            "qty": 10 * i,
        }
        for i in range(1, n + 1)
    ]


def _fill_reply(xlsx_bytes, prices: dict[str, float], **extra):
    """Take a generated workbook and fill in supplier prices; return new bytes."""
    wb = load_workbook(io.BytesIO(xlsx_bytes))
    ws = wb[QUOTE_SHEET]
    price_col = QUOTE_HEADERS.index("Unit Price NAD") + 1
    lead_col = QUOTE_HEADERS.index("Lead time (days)") + 1
    valid_col = QUOTE_HEADERS.index("Validity (days)") + 1
    stock_col = QUOTE_HEADERS.index("In stock Y/N") + 1
    brand_col = QUOTE_HEADERS.index("Brand/Model") + 1
    for row in range(FIRST_DATA_ROW, ws.max_row + 1):
        line_id = ws.cell(row=row, column=1).value
        if line_id in prices:
            ws.cell(row=row, column=price_col, value=prices[line_id])
            ws.cell(row=row, column=lead_col, value=extra.get("lead", 7))
            ws.cell(row=row, column=valid_col, value=extra.get("validity", 30))
            ws.cell(row=row, column=stock_col, value=extra.get("stock", "Y"))
            ws.cell(row=row, column=brand_col, value=extra.get("brand", "Acme"))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 1. XLSX generation
# ---------------------------------------------------------------------------

class TestXlsxGeneration:

    def test_produces_three_sheets(self):
        data = build_supplier_xlsx(uuid.uuid4(), uuid.uuid4(), _sample_lines())
        wb = load_workbook(io.BytesIO(data))
        assert QUOTE_SHEET in wb.sheetnames
        assert INSTRUCTIONS_SHEET in wb.sheetnames
        assert META_SHEET in wb.sheetnames

    def test_headers_match_spec(self):
        data = build_supplier_xlsx(uuid.uuid4(), uuid.uuid4(), _sample_lines())
        ws = load_workbook(io.BytesIO(data))[QUOTE_SHEET]
        headers = [ws.cell(row=1, column=c).value for c in range(1, len(QUOTE_HEADERS) + 1)]
        assert headers == QUOTE_HEADERS

    def test_only_supplier_lines_present(self):
        lines = _sample_lines(3)
        data = build_supplier_xlsx(uuid.uuid4(), uuid.uuid4(), lines)
        ws = load_workbook(io.BytesIO(data))[QUOTE_SHEET]
        ids = [ws.cell(row=r, column=1).value for r in range(FIRST_DATA_ROW, ws.max_row + 1)]
        assert ids == [l["line_id"] for l in lines]

    def test_line_id_column_hidden(self):
        data = build_supplier_xlsx(uuid.uuid4(), uuid.uuid4(), _sample_lines())
        ws = load_workbook(io.BytesIO(data))[QUOTE_SHEET]
        assert ws.column_dimensions["A"].hidden is True

    def test_sheet_protected_with_editable_input_cells(self):
        data = build_supplier_xlsx(uuid.uuid4(), uuid.uuid4(), _sample_lines())
        ws = load_workbook(io.BytesIO(data))[QUOTE_SHEET]
        assert ws.protection.sheet is True
        price_col = QUOTE_HEADERS.index("Unit Price NAD") + 1
        # locked source data
        assert ws.cell(row=FIRST_DATA_ROW, column=3).protection.locked is True
        # editable input cell
        assert ws.cell(row=FIRST_DATA_ROW, column=price_col).protection.locked is False

    def test_meta_sheet_hidden_with_checksum(self):
        rfq_id, supplier_id = uuid.uuid4(), uuid.uuid4()
        lines = _sample_lines()
        data = build_supplier_xlsx(rfq_id, supplier_id, lines, rfq_ref="RFQP-2026-0001")
        wb = load_workbook(io.BytesIO(data))
        meta_ws = wb[META_SHEET]
        assert meta_ws.sheet_state == "hidden"
        meta = {r[0]: r[1] for r in meta_ws.iter_rows(min_row=2, values_only=True)}
        assert meta["rfq_id"] == str(rfq_id)
        assert meta["supplier_id"] == str(supplier_id)
        assert meta["rfq_ref"] == "RFQP-2026-0001"
        assert len(meta["checksum"]) == 64
        assert meta["line_count"] == len(lines)

    def test_checksum_changes_with_line_set(self):
        rfq_id, supplier_id = uuid.uuid4(), uuid.uuid4()

        def checksum(lines):
            wb = load_workbook(io.BytesIO(build_supplier_xlsx(rfq_id, supplier_id, lines)))
            return {r[0]: r[1] for r in wb[META_SHEET].iter_rows(min_row=2, values_only=True)}["checksum"]

        a = _sample_lines(2)
        assert checksum(a) == checksum(list(reversed(a)))  # order independent
        assert checksum(a) != checksum(_sample_lines(3))

    def test_in_stock_dropdown_and_price_validation(self):
        data = build_supplier_xlsx(uuid.uuid4(), uuid.uuid4(), _sample_lines())
        ws = load_workbook(io.BytesIO(data))[QUOTE_SHEET]
        kinds = {dv.type for dv in ws.data_validations.dataValidation}
        assert "list" in kinds
        assert "decimal" in kinds
        list_dv = next(dv for dv in ws.data_validations.dataValidation if dv.type == "list")
        assert "Y" in list_dv.formula1 and "N" in list_dv.formula1

    def test_conditional_formatting_present(self):
        data = build_supplier_xlsx(uuid.uuid4(), uuid.uuid4(), _sample_lines())
        ws = load_workbook(io.BytesIO(data))[QUOTE_SHEET]
        assert len(list(ws.conditional_formatting)) >= 1

    def test_handles_empty_line_list(self):
        data = build_supplier_xlsx(uuid.uuid4(), uuid.uuid4(), [])
        ws = load_workbook(io.BytesIO(data))[QUOTE_SHEET]
        assert [ws.cell(row=1, column=c).value for c in range(1, len(QUOTE_HEADERS) + 1)] == QUOTE_HEADERS

    def test_filename_sanitized(self):
        assert xlsx_filename("RFQP-2026-0001", "Acme Trading & Supplies CC").endswith(".xlsx")
        assert " " not in xlsx_filename("RFQP-2026-0001", "Acme Trading & Supplies CC")


# ---------------------------------------------------------------------------
# 2. Email template
# ---------------------------------------------------------------------------

class TestEmailTemplate:

    def test_subject_and_body_generated(self, db, client, auth_headers, tender_id):
        from app.models.supplier import Supplier
        from app.models.tender import Tender

        sid = _mk_supplier(client, auth_headers, name="Namib Hardware CC")
        supplier = db.query(Supplier).filter(Supplier.id == uuid.UUID(sid)).first()
        tender = db.query(Tender).filter(Tender.id == uuid.UUID(tender_id)).first()
        rfq = RFQ(
            owner_id=tender.owner_id, tender_id=tender.id, rfq_number="RFQ-2026-9001",
            ref="RFQP-2026-9001", status="draft",
            due_at=datetime.utcnow() + timedelta(days=5),
        )
        out = generate_email_template(rfq, supplier, _sample_lines(2), tender=tender)
        assert "RFQP-2026-9001" in out["subject"]
        assert tender.title in out["subject"]
        assert "Namib Hardware CC" in out["body"]
        assert "NAD" in out["body"]
        assert "Test item 1" in out["body"]
        assert len(out["subject"]) <= 250

    def test_uses_contact_person_when_available(self, db, client, auth_headers, tender_id):
        from app.models.supplier import Supplier
        from app.models.tender import Tender

        sid = _mk_supplier(client, auth_headers)
        supplier = db.query(Supplier).filter(Supplier.id == uuid.UUID(sid)).first()
        supplier.contact_person = "Ms. Shikongo"
        db.commit()
        tender = db.query(Tender).filter(Tender.id == uuid.UUID(tender_id)).first()
        rfq = RFQ(owner_id=tender.owner_id, tender_id=tender.id, rfq_number="RFQ-X", ref="RFQP-X")
        out = generate_email_template(rfq, supplier, _sample_lines(1), tender=tender)
        assert "Dear Ms. Shikongo" in out["body"]

    def test_mentions_attachment_name(self, db, client, auth_headers, tender_id):
        from app.models.supplier import Supplier
        from app.models.tender import Tender

        sid = _mk_supplier(client, auth_headers)
        supplier = db.query(Supplier).filter(Supplier.id == uuid.UUID(sid)).first()
        tender = db.query(Tender).filter(Tender.id == uuid.UUID(tender_id)).first()
        rfq = RFQ(owner_id=tender.owner_id, tender_id=tender.id, rfq_number="RFQ-Y", ref="RFQP-Y")
        out = generate_email_template(rfq, supplier, [], tender=tender, attachment_name="MYFILE.xlsx")
        assert "MYFILE.xlsx" in out["body"]


# ---------------------------------------------------------------------------
# 3. Package generation
# ---------------------------------------------------------------------------

class TestPackageGeneration:

    def test_creates_rfq_with_recipients_and_items(self, client, auth_headers, tender_id, db):
        _mk_supplier(client, auth_headers, name="Supplier A")
        _mk_supplier(client, auth_headers, name="Supplier B")
        _mk_boq(client, auth_headers, tender_id, "1.1", "Cement 42.5N", 100, "BAG")

        resp = client.post(f"/api/v1/tenders/{tender_id}/rfqs/generate", json={}, headers=auth_headers)
        assert resp.status_code == 201, resp.text
        body = resp.json()
        assert body["recipient_count"] == 2
        assert body["ref"].startswith("RFQP-")
        assert body["status"] == "draft"

        rfq = db.query(RFQ).filter(RFQ.id == uuid.UUID(body["id"])).first()
        assert db.query(RFQRecipient).filter(RFQRecipient.rfq_id == rfq.id).count() == 2
        assert db.query(RFQItem).filter(RFQItem.rfq_id == rfq.id).count() == 2

    def test_reply_alias_is_unique_per_recipient(self, client, auth_headers, tender_id, db):
        _mk_supplier(client, auth_headers, name="Supplier A")
        _mk_supplier(client, auth_headers, name="Supplier B")
        _mk_boq(client, auth_headers, tender_id, "1.1", "Cement", 10)
        resp = client.post(f"/api/v1/tenders/{tender_id}/rfqs/generate", json={}, headers=auth_headers)
        aliases = [r["reply_alias"] for r in resp.json()["recipients"]]
        assert all(aliases) and len(set(aliases)) == 2

    def test_respects_supplier_matches(self, client, auth_headers, tender_id, db):
        """When boq_supplier_matches exist, each supplier gets only its own lines."""
        sid_a = _mk_supplier(client, auth_headers, name="Cement Co")
        sid_b = _mk_supplier(client, auth_headers, name="Steel Co")
        boq_a = _mk_boq(client, auth_headers, tender_id, "1.1", "Cement 42.5N", 100, "BAG")
        boq_b = _mk_boq(client, auth_headers, tender_id, "1.2", "Steel rebar Y12", 40, "EA")

        db.add(BoqSupplierMatch(tender_id=uuid.UUID(tender_id), boq_item_id=uuid.UUID(boq_a),
                                supplier_id=uuid.UUID(sid_a), match_score=0.9, rank=1))
        db.add(BoqSupplierMatch(tender_id=uuid.UUID(tender_id), boq_item_id=uuid.UUID(boq_b),
                                supplier_id=uuid.UUID(sid_b), match_score=0.8, rank=1))
        db.commit()

        resp = client.post(f"/api/v1/tenders/{tender_id}/rfqs/generate", json={}, headers=auth_headers)
        assert resp.status_code == 201
        detail = client.get(f"/api/v1/rfqs/{resp.json()['id']}/package", headers=auth_headers).json()
        by_supplier = {r["supplier_name"]: r for r in detail["recipients"]}
        assert by_supplier["Cement Co"]["item_count"] == 1
        assert by_supplier["Steel Co"]["item_count"] == 1
        assert by_supplier["Cement Co"]["items"][0]["line_code"] == "1.1"
        assert by_supplier["Steel Co"]["items"][0]["line_code"] == "1.2"

    def test_supplier_ids_filter(self, client, auth_headers, tender_id):
        sid_a = _mk_supplier(client, auth_headers, name="Only Me")
        _mk_supplier(client, auth_headers, name="Not Me")
        _mk_boq(client, auth_headers, tender_id, "1.1", "Cement", 10)
        resp = client.post(f"/api/v1/tenders/{tender_id}/rfqs/generate",
                           json={"supplier_ids": [sid_a]}, headers=auth_headers)
        assert resp.status_code == 201
        assert resp.json()["recipient_count"] == 1
        assert resp.json()["recipients"][0]["supplier_name"] == "Only Me"

    def test_rejects_tender_without_boq(self, client, auth_headers, tender_id):
        _mk_supplier(client, auth_headers)
        resp = client.post(f"/api/v1/tenders/{tender_id}/rfqs/generate", json={}, headers=auth_headers)
        assert resp.status_code == 400
        assert "BoQ" in resp.json()["detail"]

    def test_rejects_tender_without_suppliers(self, client, auth_headers, tender_id):
        _mk_boq(client, auth_headers, tender_id, "1.1", "Cement", 10)
        resp = client.post(f"/api/v1/tenders/{tender_id}/rfqs/generate", json={}, headers=auth_headers)
        assert resp.status_code == 400

    def test_service_raises_on_unknown_tender(self, db):
        with pytest.raises(ValueError):
            generate_rfq_package(db, uuid.uuid4())

    def test_due_at_defaults_when_not_supplied(self, client, auth_headers, tender_id):
        _mk_supplier(client, auth_headers)
        _mk_boq(client, auth_headers, tender_id, "1.1", "Cement", 10)
        resp = client.post(f"/api/v1/tenders/{tender_id}/rfqs/generate", json={}, headers=auth_headers)
        assert resp.json()["due_at"] is not None


# ---------------------------------------------------------------------------
# 4. Response parsing
# ---------------------------------------------------------------------------

class TestNumberCoercion:

    @pytest.mark.parametrize("raw,expected", [
        (1234.5, 1234.5), ("1234.5", 1234.5), ("N$ 1,234.50", 1234.5),
        ("1.234,50", 1234.5), ("NAD 250", 250.0), ("", None), (None, None),
        ("n/a", None), ("TBC", None),
    ])
    def test_to_float(self, raw, expected):
        assert _to_float(raw) == expected

    @pytest.mark.parametrize("raw,expected", [
        ("Y", True), ("yes", True), ("N", False), ("no", False), ("maybe", None), (None, None),
    ])
    def test_to_bool(self, raw, expected):
        assert _to_bool(raw) == expected


class TestResponseParsing:

    def test_parses_completed_workbook(self, tmp_path):
        lines = _sample_lines(3)
        data = build_supplier_xlsx(uuid.uuid4(), uuid.uuid4(), lines)
        prices = {l["line_id"]: 100.0 + i for i, l in enumerate(lines)}
        filled = _fill_reply(data, prices)
        path = tmp_path / "reply.xlsx"
        path.write_bytes(filled)

        result = parse_rfq_response(str(path))
        assert result["parsed_count"] == 3
        assert result["skipped_count"] == 0
        first = result["rows"][0]
        assert first["line_id"] == lines[0]["line_id"]
        assert first["unit_price"] == 100.0
        assert first["lead_time_days"] == 7
        assert first["validity_days"] == 30
        assert first["in_stock"] is True
        assert first["brand_model"] == "Acme"
        assert first["currency"] == "NAD"

    def test_meta_survives_round_trip(self, tmp_path):
        rfq_id, supplier_id = uuid.uuid4(), uuid.uuid4()
        lines = _sample_lines(1)
        data = build_supplier_xlsx(rfq_id, supplier_id, lines, rfq_ref="RFQP-2026-0042")
        filled = _fill_reply(data, {lines[0]["line_id"]: 55.0})
        path = tmp_path / "reply.xlsx"
        path.write_bytes(filled)
        result = parse_rfq_response(str(path))
        assert result["meta"]["rfq_id"] == str(rfq_id)
        assert result["meta"]["supplier_id"] == str(supplier_id)
        assert result["meta"]["rfq_ref"] == "RFQP-2026-0042"

    def test_unpriced_lines_are_skipped_not_guessed(self, tmp_path):
        lines = _sample_lines(3)
        data = build_supplier_xlsx(uuid.uuid4(), uuid.uuid4(), lines)
        filled = _fill_reply(data, {lines[0]["line_id"]: 99.0})  # only line 1 priced
        path = tmp_path / "partial.xlsx"
        path.write_bytes(filled)
        result = parse_rfq_response(str(path))
        assert result["parsed_count"] == 1
        assert result["skipped_count"] == 2
        assert all("No unit price" in e["error"] for e in result["errors"])

    def test_negative_price_rejected(self, tmp_path):
        lines = _sample_lines(1)
        data = build_supplier_xlsx(uuid.uuid4(), uuid.uuid4(), lines)
        filled = _fill_reply(data, {lines[0]["line_id"]: -10.0})
        path = tmp_path / "neg.xlsx"
        path.write_bytes(filled)
        result = parse_rfq_response(str(path))
        assert result["parsed_count"] == 0
        assert any("Negative" in e["error"] for e in result["errors"])

    def test_unknown_line_id_rejected_when_expected_set_given(self, tmp_path):
        lines = _sample_lines(1)
        data = build_supplier_xlsx(uuid.uuid4(), uuid.uuid4(), lines)
        filled = _fill_reply(data, {lines[0]["line_id"]: 42.0})
        path = tmp_path / "wrong.xlsx"
        path.write_bytes(filled)
        result = parse_rfq_response(str(path), expected_line_ids={str(uuid.uuid4())})
        assert result["parsed_count"] == 0
        assert any("does not belong" in e["error"] for e in result["errors"])

    def test_parses_csv_reply(self, tmp_path):
        line_id = str(uuid.uuid4())
        path = tmp_path / "reply.csv"
        with path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(QUOTE_HEADERS)
            w.writerow([line_id, "1.1", "Cement", "42.5N", "BAG", 100, "PPC", "125.50", "5", "30", "Y", "bulk"])
        result = parse_rfq_response(str(path))
        assert result["parsed_count"] == 1
        assert result["rows"][0]["unit_price"] == 125.50
        assert result["rows"][0]["line_id"] == line_id

    def test_duplicate_line_ids_flagged(self, tmp_path):
        line_id = str(uuid.uuid4())
        path = tmp_path / "dupe.csv"
        with path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(QUOTE_HEADERS)
            w.writerow([line_id, "1.1", "Cement", "", "BAG", 100, "", "10", "", "", "", ""])
            w.writerow([line_id, "1.1", "Cement", "", "BAG", 100, "", "20", "", "", "", ""])
        result = parse_rfq_response(str(path))
        assert result["parsed_count"] == 1
        assert any("Duplicate" in e["error"] for e in result["errors"])

    def test_missing_line_id_column_errors(self, tmp_path):
        path = tmp_path / "bad.csv"
        with path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["Description", "Unit Price NAD"])
            w.writerow(["Cement", "100"])
        result = parse_rfq_response(str(path))
        assert result["parsed_count"] == 0
        assert any("Line ID" in e["error"] for e in result["errors"])

    def test_missing_file_reports_error(self, tmp_path):
        result = parse_rfq_response(str(tmp_path / "nope.xlsx"))
        assert result["parsed_count"] == 0
        assert result["errors"]

    def test_unrecognized_workbook_reports_error(self, tmp_path):
        wb = Workbook()
        wb.active["A1"] = "totally unrelated"
        path = tmp_path / "junk.xlsx"
        wb.save(path)
        result = parse_rfq_response(str(path))
        assert result["parsed_count"] == 0
        assert any("header" in e["error"].lower() for e in result["errors"])


# ---------------------------------------------------------------------------
# 5. API endpoints
# ---------------------------------------------------------------------------

class TestApiEndpoints:

    def test_generate_requires_auth(self, client, tender_id):
        assert client.post(f"/api/v1/tenders/{tender_id}/rfqs/generate", json={}).status_code == 401

    def test_generate_404_for_unknown_tender(self, client, auth_headers):
        resp = client.post(f"/api/v1/tenders/{uuid.uuid4()}/rfqs/generate", json={}, headers=auth_headers)
        assert resp.status_code == 404

    def test_get_package(self, client, auth_headers, package):
        resp = client.get(f"/api/v1/rfqs/{package['rfq_id']}/package", headers=auth_headers)
        assert resp.status_code == 200
        body = resp.json()
        assert body["ref"] == package["ref"]
        assert body["recipient_count"] == 1
        assert len(body["recipients"][0]["items"]) == 2

    def test_get_package_404(self, client, auth_headers):
        assert client.get(f"/api/v1/rfqs/{uuid.uuid4()}/package", headers=auth_headers).status_code == 404

    def test_legacy_detail_includes_recipients(self, client, auth_headers, package):
        body = client.get(f"/api/v1/rfqs/{package['rfq_id']}", headers=auth_headers).json()
        assert body["recipient_count"] == 1
        assert body["ref"] == package["ref"]

    def test_download_xlsx(self, client, auth_headers, package):
        resp = client.get(
            f"/api/v1/rfqs/{package['rfq_id']}/recipients/{package['recipient_id']}/xlsx",
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert resp.headers["content-type"] == XLSX_MIME
        assert ".xlsx" in resp.headers["content-disposition"]
        wb = load_workbook(io.BytesIO(resp.content))
        assert QUOTE_SHEET in wb.sheetnames
        assert wb[QUOTE_SHEET].max_row == FIRST_DATA_ROW + 1  # 2 lines

    def test_download_xlsx_404_for_bad_recipient(self, client, auth_headers, package):
        resp = client.get(
            f"/api/v1/rfqs/{package['rfq_id']}/recipients/{uuid.uuid4()}/xlsx", headers=auth_headers
        )
        assert resp.status_code == 404

    def test_email_preview(self, client, auth_headers, package):
        resp = client.get(
            f"/api/v1/rfqs/{package['rfq_id']}/recipients/{package['recipient_id']}/email",
            headers=auth_headers,
        )
        assert resp.status_code == 200
        body = resp.json()
        assert package["ref"] in body["subject"]
        assert body["line_count"] == 2
        assert body["attachment_name"].endswith(".xlsx")

    def test_send_logs_message_and_updates_status(self, client, auth_headers, package, db):
        resp = client.post(
            f"/api/v1/rfqs/{package['rfq_id']}/recipients/{package['recipient_id']}/send",
            headers=auth_headers,
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["status"] == "sent"
        assert body["subject"]
        assert len(body["attachments"]) == 1

        recipient = db.query(RFQRecipient).filter(
            RFQRecipient.id == uuid.UUID(package["recipient_id"])
        ).first()
        db.refresh(recipient)
        assert recipient.status == "sent"
        assert recipient.sent_at is not None
        assert recipient.last_email_id is not None
        msgs = db.query(RFQMessage).filter(RFQMessage.recipient_id == recipient.id).all()
        assert len(msgs) == 1 and msgs[0].direction == "out"

    def test_send_blocked_without_email(self, client, auth_headers, tender_id, db):
        sid = _mk_supplier(client, auth_headers, email=None)
        _mk_boq(client, auth_headers, tender_id, "1.1", "Cement", 10)
        gen = client.post(f"/api/v1/tenders/{tender_id}/rfqs/generate",
                          json={"supplier_ids": [sid]}, headers=auth_headers).json()
        resp = client.post(
            f"/api/v1/rfqs/{gen['id']}/recipients/{gen['recipients'][0]['id']}/send",
            headers=auth_headers,
        )
        assert resp.status_code == 400

    def test_messages_listing(self, client, auth_headers, package):
        client.post(f"/api/v1/rfqs/{package['rfq_id']}/recipients/{package['recipient_id']}/send",
                    headers=auth_headers)
        resp = client.get(
            f"/api/v1/rfqs/{package['rfq_id']}/recipients/{package['recipient_id']}/messages",
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["total"] == 1

    def test_import_and_accept_roundtrip(self, client, auth_headers, package, db):
        rfq_id, rid = package["rfq_id"], package["recipient_id"]
        xlsx = client.get(f"/api/v1/rfqs/{rfq_id}/recipients/{rid}/xlsx", headers=auth_headers).content

        ws = load_workbook(io.BytesIO(xlsx))[QUOTE_SHEET]
        line_ids = [ws.cell(row=r, column=1).value for r in range(FIRST_DATA_ROW, ws.max_row + 1)]
        filled = _fill_reply(xlsx, {line_ids[0]: 150.0, line_ids[1]: 275.25})

        resp = client.post(
            f"/api/v1/rfqs/{rfq_id}/recipients/{rid}/import",
            files={"file": ("reply.xlsx", filled, XLSX_MIME)},
            headers=auth_headers,
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["parsed"] is True
        assert body["parsed_count"] == 2
        assert body["recipient_status"] == "replied"

        # Nothing written to price tables yet — human must accept
        assert db.query(Quote).filter(Quote.source_kind == "rfq_response").count() == 0

        accept = client.post(f"/api/v1/rfqs/{rfq_id}/recipients/{rid}/accept", headers=auth_headers)
        assert accept.status_code == 200, accept.text
        assert accept.json()["accepted"] == 2
        assert accept.json()["recipient_status"] == "imported"

        quotes = db.query(Quote).filter(Quote.source_kind == "rfq_response").all()
        assert len(quotes) == 2
        assert all(q.rfq_response_id is not None for q in quotes)
        assert all(q.evidence_ref and package["ref"] in q.evidence_ref for q in quotes)
        assert {float(q.unit_price) for q in quotes} == {150.0, 275.25}

        sq = db.query(SupplierQuote).filter(SupplierQuote.source_kind == "rfq_response").all()
        assert len(sq) == 2
        assert all(s.evidence_ref for s in sq)

        items = db.query(RFQItem).filter(RFQItem.recipient_id == uuid.UUID(rid)).all()
        assert all(i.is_quoted for i in items)

    def test_import_rejects_bad_extension(self, client, auth_headers, package):
        resp = client.post(
            f"/api/v1/rfqs/{package['rfq_id']}/recipients/{package['recipient_id']}/import",
            files={"file": ("reply.exe", b"MZ junk", "application/octet-stream")},
            headers=auth_headers,
        )
        assert resp.status_code == 400

    def test_import_rejects_empty_file(self, client, auth_headers, package):
        resp = client.post(
            f"/api/v1/rfqs/{package['rfq_id']}/recipients/{package['recipient_id']}/import",
            files={"file": ("reply.csv", b"", "text/csv")},
            headers=auth_headers,
        )
        assert resp.status_code == 400

    def test_accept_without_import_404(self, client, auth_headers, package):
        resp = client.post(
            f"/api/v1/rfqs/{package['rfq_id']}/recipients/{package['recipient_id']}/accept",
            headers=auth_headers,
        )
        assert resp.status_code == 404

    def test_accept_rejects_unparsed_response(self, client, auth_headers, package, db):
        rfq_id, rid = package["rfq_id"], package["recipient_id"]
        csv_body = ("Line ID,Unit Price NAD\n" + f"{uuid.uuid4()},\n").encode()
        imported = client.post(
            f"/api/v1/rfqs/{rfq_id}/recipients/{rid}/import",
            files={"file": ("reply.csv", csv_body, "text/csv")},
            headers=auth_headers,
        )
        assert imported.status_code == 200
        assert imported.json()["parsed"] is False
        resp = client.post(f"/api/v1/rfqs/{rfq_id}/recipients/{rid}/accept", headers=auth_headers)
        assert resp.status_code == 400

    def test_responses_listing(self, client, auth_headers, package):
        rfq_id, rid = package["rfq_id"], package["recipient_id"]
        xlsx = client.get(f"/api/v1/rfqs/{rfq_id}/recipients/{rid}/xlsx", headers=auth_headers).content
        ws = load_workbook(io.BytesIO(xlsx))[QUOTE_SHEET]
        line_ids = [ws.cell(row=r, column=1).value for r in range(FIRST_DATA_ROW, ws.max_row + 1)]
        filled = _fill_reply(xlsx, {line_ids[0]: 10.0})
        client.post(f"/api/v1/rfqs/{rfq_id}/recipients/{rid}/import",
                    files={"file": ("reply.xlsx", filled, XLSX_MIME)}, headers=auth_headers)
        resp = client.get(f"/api/v1/rfqs/{rfq_id}/recipients/{rid}/responses", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["total"] == 1
        assert resp.json()["items"][0]["parsed_count"] == 1

    def test_endpoints_require_auth(self, client, package):
        rfq_id, rid = package["rfq_id"], package["recipient_id"]
        assert client.get(f"/api/v1/rfqs/{rfq_id}/package").status_code == 401
        assert client.get(f"/api/v1/rfqs/{rfq_id}/recipients/{rid}/xlsx").status_code == 401
        assert client.post(f"/api/v1/rfqs/{rfq_id}/recipients/{rid}/send").status_code == 401
        assert client.post(f"/api/v1/rfqs/{rfq_id}/recipients/{rid}/accept").status_code == 401

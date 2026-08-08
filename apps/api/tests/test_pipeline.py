"""
Tests for the Auto-Pilot Pipeline (models, services, orchestrator, router).

Covers:
  - normalize_description / normalized_sku
  - BoQ line parsing
  - Job creation, execution, failure handling
  - Stage handlers: ocr_process, extract_metadata, extract_boq,
    match_suppliers, price_search, cost_compute, report_generate
  - Price waterfall (memory -> quote -> catalog -> osint -> UNKNOWN)
  - Approval blocking on UNKNOWN prices
  - API endpoints (trigger / status / report / approve / job re-run)
"""
from __future__ import annotations

import io
import json
import uuid
from datetime import date, timedelta

import pytest

from app.models.pipeline import (
    PIPELINE_STAGES,
    TRIGGER_STAGES,
    BoqSupplierMatch,
    Evidence,
    PipelineJob,
    PriceMemory,
    Quote,
    TenderReport,
)
from app.models.supplier import Supplier
from app.models.tender import BoqItem, Tender


SAMPLE_BOQ_TEXT = """%PDF-1.4
BILL OF QUANTITIES
Tender No: MTS-2026-0042
Closing Date: 15/12/2026
Item  Description  Unit  Qty
1.1  Portland Cement 42.5N  bags  120
1.2  River sand washed  m3  45.5
2.1  Ceramic floor tiles 600x600  m2  1,250
2.2  Office chairs leather  pcs  30
Notes: contractor to verify all quantities on site.
"""


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def boq_document(client, auth_headers, tender_id):
    """Upload a text-based fake PDF containing a parseable BoQ table."""
    resp = client.post(
        f"/api/v1/tenders/{tender_id}/documents",
        files={"file": ("boq.pdf", io.BytesIO(SAMPLE_BOQ_TEXT.encode()), "application/pdf")},
        headers=auth_headers,
    )
    assert resp.status_code == 201
    return resp.json()["id"]


@pytest.fixture
def supplier_id(client, auth_headers):
    resp = client.post("/api/v1/suppliers", json={
        "company_name": "Namib Building Supplies CC",
        "contact_person": "Jan Visser",
        "email": "jan@namibbuild.na",
        "phone": "+264811234567",
        "location": "Windhoek",
        "product_categories": "cement, sand, tiles, ceramic, aggregate",
        "reliability_score": 4,
    }, headers=auth_headers)
    assert resp.status_code in (200, 201)
    return resp.json()["id"]


# ---------------------------------------------------------------------------
# normalize_description
# ---------------------------------------------------------------------------

class TestNormalizeDescription:
    def test_returns_triple(self):
        from app.services.pipeline import normalize_description
        canonical, uom, specs = normalize_description("Portland Cement 42.5N in 50kg bags")
        assert isinstance(canonical, str)
        assert isinstance(specs, list)
        assert uom == "bag"

    def test_empty_and_none(self):
        from app.services.pipeline import normalize_description
        assert normalize_description("") == ("", None, [])
        assert normalize_description(None) == ("", None, [])
        assert normalize_description("   ") == ("", None, [])

    def test_strips_filler_words(self):
        from app.services.pipeline import normalize_description
        canonical, _, _ = normalize_description("Supply and deliver the Portland Cement")
        assert "supply" not in canonical
        assert "deliver" not in canonical
        assert "the" not in canonical
        assert "cement" in canonical
        assert "portland" in canonical

    def test_canonical_is_order_independent(self):
        from app.services.pipeline import normalize_description
        a, _, _ = normalize_description("Cement Portland")
        b, _, _ = normalize_description("Portland Cement")
        assert a == b

    def test_detects_square_metres(self):
        from app.services.pipeline import normalize_description
        _, uom, _ = normalize_description("Floor screed sqm")
        assert uom == "m2"
        _, uom2, _ = normalize_description("Paving area in m2")
        assert uom2 == "m2"

    def test_detects_cubic_metres(self):
        from app.services.pipeline import normalize_description
        _, uom, _ = normalize_description("Excavation in soft material m3")
        assert uom == "m3"

    def test_detects_pieces(self):
        from app.services.pipeline import normalize_description
        _, uom, _ = normalize_description("Office chairs 30 pcs")
        assert uom == "pcs"

    def test_detects_roll_and_box(self):
        from app.services.pipeline import normalize_description
        _, uom_roll, _ = normalize_description("Bitumen membrane roll")
        assert uom_roll == "roll"
        _, uom_box, _ = normalize_description("Screws in a box")
        assert uom_box == "box"

    def test_detects_kg_and_litre(self):
        from app.services.pipeline import normalize_description
        _, uom_kg, _ = normalize_description("Steel reinforcement kg")
        assert uom_kg == "kg"
        _, uom_l, _ = normalize_description("Paint in litres")
        assert uom_l == "l"

    def test_extracts_specs(self):
        from app.services.pipeline import normalize_description
        _, _, specs = normalize_description("Steel pipe 25mm x 6m length")
        assert any("25mm" in s for s in specs)

    def test_uom_tokens_not_in_canonical(self):
        from app.services.pipeline import normalize_description
        canonical, _, _ = normalize_description("Portland cement, 50 kg bag")
        assert "kg" not in canonical.split()
        assert "bag" not in canonical.split()
        assert "cement" in canonical

    def test_no_uom_returns_none(self):
        from app.services.pipeline import normalize_description
        _, uom, _ = normalize_description("Office Chair Leather")
        assert uom is None


class TestNormalizedSku:
    def test_includes_uom(self):
        from app.services.pipeline import normalized_sku
        sku = normalized_sku("Portland cement bags")
        assert "|bag" in sku

    def test_stable_across_phrasing(self):
        from app.services.pipeline import normalized_sku
        assert normalized_sku("Supply Portland Cement bags") == normalized_sku("Portland cement in bags")

    def test_empty(self):
        from app.services.pipeline import normalized_sku
        assert normalized_sku("") == ""


# ---------------------------------------------------------------------------
# BoQ line parsing
# ---------------------------------------------------------------------------

class TestParseBoqLines:
    def test_parses_sample_table(self):
        from app.services.pipeline import parse_boq_lines
        rows = parse_boq_lines(SAMPLE_BOQ_TEXT)
        assert len(rows) == 4
        assert rows[0]["item_number"] == "1.1"
        assert rows[0]["quantity"] == 120.0
        assert rows[0]["unit"] == "bags"

    def test_parses_thousands_separator(self):
        from app.services.pipeline import parse_boq_lines
        rows = parse_boq_lines(SAMPLE_BOQ_TEXT)
        tiles = [r for r in rows if "tiles" in r["description"].lower()][0]
        assert tiles["quantity"] == 1250.0

    def test_parses_decimal_quantity(self):
        from app.services.pipeline import parse_boq_lines
        rows = parse_boq_lines(SAMPLE_BOQ_TEXT)
        sand = [r for r in rows if "sand" in r["description"].lower()][0]
        assert sand["quantity"] == 45.5

    def test_ignores_prose(self):
        from app.services.pipeline import parse_boq_lines
        rows = parse_boq_lines("This is a normal sentence with no table structure at all.")
        assert rows == []

    def test_ignores_header_row(self):
        from app.services.pipeline import parse_boq_lines
        rows = parse_boq_lines(SAMPLE_BOQ_TEXT)
        assert all(r["description"].lower() != "description" for r in rows)

    def test_handles_pipe_delimited(self):
        from app.services.pipeline import parse_boq_lines
        rows = parse_boq_lines("3.1 | Galvanised sheeting | m2 | 220")
        assert len(rows) == 1
        assert rows[0]["quantity"] == 220.0

    def test_empty_text(self):
        from app.services.pipeline import parse_boq_lines
        assert parse_boq_lines("") == []

    def test_snippet_recorded(self):
        from app.services.pipeline import parse_boq_lines
        rows = parse_boq_lines(SAMPLE_BOQ_TEXT)
        assert all(r["snippet"] for r in rows)


# ---------------------------------------------------------------------------
# Job management
# ---------------------------------------------------------------------------

class TestJobManagement:
    def test_trigger_creates_all_stages(self, db, client, auth_headers, tender_id):
        from app.services.pipeline import trigger_pipeline
        jobs = trigger_pipeline(db, uuid.UUID(tender_id))
        assert len(jobs) == len(TRIGGER_STAGES)
        assert [j.stage for j in jobs] == TRIGGER_STAGES
        assert all(j.status == "pending" for j in jobs)

    def test_trigger_unknown_tender_raises(self, db):
        from app.services.pipeline import trigger_pipeline
        with pytest.raises(ValueError):
            trigger_pipeline(db, uuid.uuid4())

    def test_create_job_rejects_unknown_stage(self, db, client, auth_headers, tender_id):
        from app.services.pipeline import create_job
        with pytest.raises(ValueError):
            create_job(db, uuid.UUID(tender_id), "not_a_stage")

    def test_sequence_is_ordered(self, db, client, auth_headers, tender_id):
        from app.services.pipeline import trigger_pipeline, list_jobs
        trigger_pipeline(db, uuid.UUID(tender_id))
        jobs = list_jobs(db, uuid.UUID(tender_id))
        assert [j.sequence for j in jobs] == list(range(len(TRIGGER_STAGES)))

    def test_run_job_unknown_id_raises(self, db):
        from app.services.pipeline import run_job
        with pytest.raises(ValueError):
            run_job(db, uuid.uuid4())

    def test_failed_job_records_error(self, db, client, auth_headers, tender_id):
        from app.services.pipeline import create_job, run_job, get_job
        job = create_job(db, uuid.UUID(tender_id), "extract_metadata")
        # Delete tender so handler raises
        db.query(Tender).filter(Tender.id == uuid.UUID(tender_id)).delete()
        db.commit()
        with pytest.raises(Exception):
            run_job(db, job.id)
        refreshed = get_job(db, job.id)
        assert refreshed.status == "failed"
        assert refreshed.error_message

    def test_all_stages_have_handlers(self):
        from app.services import pipeline as p
        for stage in PIPELINE_STAGES:
            assert hasattr(p, f"job_{stage}"), f"missing handler for {stage}"


# ---------------------------------------------------------------------------
# Stage handlers
# ---------------------------------------------------------------------------

class TestStageHandlers:
    def test_av_scan(self, db, client, auth_headers, tender_id, boq_document):
        from app.services.pipeline import create_job, run_job
        job = create_job(db, uuid.UUID(tender_id), "av_scan")
        result = run_job(db, job.id)
        assert result["scanned"] >= 1
        assert result["clean"] >= 1

    def test_ocr_process_updates_document(self, db, client, auth_headers, tender_id, boq_document):
        from app.services.pipeline import create_job, run_job
        from app.models.tender import TenderDocument
        job = create_job(db, uuid.UUID(tender_id), "ocr_process")
        result = run_job(db, job.id)
        assert result["documents"] == 1
        doc = db.query(TenderDocument).filter(TenderDocument.id == uuid.UUID(boq_document)).first()
        assert doc.ocr_status == "DONE"
        assert doc.ocr_confidence is not None

    def test_ocr_process_records_evidence(self, db, client, auth_headers, tender_id, boq_document):
        from app.services.pipeline import create_job, run_job
        job = create_job(db, uuid.UUID(tender_id), "ocr_process")
        run_job(db, job.id)
        count = db.query(Evidence).filter(Evidence.tender_id == uuid.UUID(tender_id)).count()
        assert count > 0

    def test_extract_metadata_finds_fields(self, db, client, auth_headers, tender_id, boq_document):
        from app.services.pipeline import create_job, run_job
        job = create_job(db, uuid.UUID(tender_id), "extract_metadata")
        result = run_job(db, job.id)
        assert result["fields_found"] >= 1
        fields = {f["field"] for f in result["fields"]}
        assert "tender_number" in fields

    def test_extract_metadata_surfaces_conflicts(self, db, client, auth_headers, tender_id, boq_document):
        from app.services.pipeline import create_job, run_job
        job = create_job(db, uuid.UUID(tender_id), "extract_metadata")
        result = run_job(db, job.id)
        # Fixture tender_number is TEST-2026-001; document says MTS-2026-0042
        conflicts = [c for c in result["conflicts"] if c["field"] == "tender_number"]
        assert conflicts
        assert conflicts[0]["resolution"] == "MANUAL_REVIEW"

    def test_extract_boq_creates_items(self, db, client, auth_headers, tender_id, boq_document):
        from app.services.pipeline import create_job, run_job
        job = create_job(db, uuid.UUID(tender_id), "extract_boq")
        result = run_job(db, job.id)
        assert result["items_created"] == 4
        items = db.query(BoqItem).filter(BoqItem.tender_id == uuid.UUID(tender_id)).all()
        assert len(items) == 4
        assert all(i.status == "UNPRICED" for i in items)

    def test_extract_boq_is_idempotent(self, db, client, auth_headers, tender_id, boq_document):
        from app.services.pipeline import create_job, run_job
        run_job(db, create_job(db, uuid.UUID(tender_id), "extract_boq").id)
        second = run_job(db, create_job(db, uuid.UUID(tender_id), "extract_boq").id)
        assert second["items_created"] == 0
        assert second["items_updated"] == 4
        assert db.query(BoqItem).filter(BoqItem.tender_id == uuid.UUID(tender_id)).count() == 4

    def test_extract_boq_links_evidence(self, db, client, auth_headers, tender_id, boq_document):
        from app.services.pipeline import create_job, run_job
        run_job(db, create_job(db, uuid.UUID(tender_id), "extract_boq").id)
        ev = db.query(Evidence).filter(
            Evidence.tender_id == uuid.UUID(tender_id),
            Evidence.field == "boq_item",
        ).all()
        assert len(ev) == 4
        assert all(e.boq_item_id is not None for e in ev)
        assert all(e.snippet for e in ev)

    def test_match_suppliers(self, db, client, auth_headers, tender_id, boq_document, supplier_id):
        from app.services.pipeline import create_job, run_job
        run_job(db, create_job(db, uuid.UUID(tender_id), "extract_boq").id)
        result = run_job(db, create_job(db, uuid.UUID(tender_id), "match_suppliers").id)
        assert result["suppliers_considered"] >= 1
        assert result["matches_created"] >= 1
        matches = db.query(BoqSupplierMatch).filter(
            BoqSupplierMatch.tender_id == uuid.UUID(tender_id)
        ).all()
        assert all(0.0 <= float(m.match_score) <= 1.0 for m in matches)
        assert all(m.match_reason for m in matches)

    def test_match_suppliers_no_suppliers(self, db, client, auth_headers, tender_id, boq_document):
        from app.services.pipeline import create_job, run_job
        run_job(db, create_job(db, uuid.UUID(tender_id), "extract_boq").id)
        result = run_job(db, create_job(db, uuid.UUID(tender_id), "match_suppliers").id)
        assert result["matches_created"] == 0
        assert result["unmatched_items"] == 4

    def test_match_suppliers_rerun_is_idempotent(self, db, client, auth_headers, tender_id, boq_document, supplier_id):
        from app.services.pipeline import create_job, run_job
        run_job(db, create_job(db, uuid.UUID(tender_id), "extract_boq").id)
        r1 = run_job(db, create_job(db, uuid.UUID(tender_id), "match_suppliers").id)
        r2 = run_job(db, create_job(db, uuid.UUID(tender_id), "match_suppliers").id)
        assert r1["matches_created"] == r2["matches_created"]

    def test_cost_compute_totals(self, db, client, auth_headers, tender_id):
        from app.services.pipeline import create_job, run_job
        item = BoqItem(
            tender_id=uuid.UUID(tender_id), description="Cement bags",
            unit="bags", quantity=10, unit_price=100.0, status="PRICED",
        )
        db.add(item)
        db.commit()
        result = run_job(db, create_job(db, uuid.UUID(tender_id), "cost_compute").id)
        assert result["items_computed"] == 1
        assert result["subtotal_excl"] == 1000.0
        assert result["vat"] == 150.0
        assert result["grand_total_incl"] == 1150.0

    def test_cost_compute_skips_unpriced(self, db, client, auth_headers, tender_id):
        from app.services.pipeline import create_job, run_job
        db.add(BoqItem(tender_id=uuid.UUID(tender_id), description="Unknown item", quantity=5))
        db.commit()
        result = run_job(db, create_job(db, uuid.UUID(tender_id), "cost_compute").id)
        assert result["items_computed"] == 0
        assert result["items_skipped_unpriced"] == 1
        assert result["subtotal_excl"] == 0.0

    def test_report_generate_sets_draft_ready(self, db, client, auth_headers, tender_id, boq_document):
        from app.services.pipeline import create_job, run_job
        run_job(db, create_job(db, uuid.UUID(tender_id), "extract_boq").id)
        result = run_job(db, create_job(db, uuid.UUID(tender_id), "report_generate").id)
        assert result["version"] == 1
        assert result["tender_status"] == "DRAFT_READY"
        tender = db.query(Tender).filter(Tender.id == uuid.UUID(tender_id)).first()
        assert tender.status == "DRAFT_READY"

    def test_report_generate_supersedes_prior(self, db, client, auth_headers, tender_id):
        from app.services.pipeline import create_job, run_job
        run_job(db, create_job(db, uuid.UUID(tender_id), "report_generate").id)
        r2 = run_job(db, create_job(db, uuid.UUID(tender_id), "report_generate").id)
        assert r2["version"] == 2
        reports = db.query(TenderReport).filter(
            TenderReport.tender_id == uuid.UUID(tender_id)
        ).order_by(TenderReport.version).all()
        assert reports[0].status == "SUPERSEDED"
        assert reports[1].status == "DRAFT"

    def test_report_payload_structure(self, db, client, auth_headers, tender_id, boq_document):
        from app.services.pipeline import create_job, run_job, latest_report
        run_job(db, create_job(db, uuid.UUID(tender_id), "extract_boq").id)
        run_job(db, create_job(db, uuid.UUID(tender_id), "report_generate").id)
        rep = latest_report(db, uuid.UUID(tender_id))
        payload = json.loads(rep.report_json)
        for key in ("tender", "documents", "boq", "suppliers", "costing", "gaps", "pipeline"):
            assert key in payload
        assert payload["boq"]["total_items"] == 4
        assert payload["gaps"]["rfq_required"] == 4


# ---------------------------------------------------------------------------
# Price waterfall
# ---------------------------------------------------------------------------

class TestPriceWaterfall:
    def test_unknown_when_no_source(self, db):
        from app.services.pipeline import resolve_price
        hit = resolve_price(db, "cement portland|bag")
        assert hit.status == "UNKNOWN"
        assert hit.price == 0.0

    def test_empty_sku_is_unknown(self, db):
        from app.services.pipeline import resolve_price
        assert resolve_price(db, "").status == "UNKNOWN"

    def test_memory_hit_wins(self, db):
        from app.services.pipeline import resolve_price
        db.add(PriceMemory(
            normalized_sku="cement portland|bag", last_confirmed_price=95.0,
            as_of=date.today(), source_ref="memory.json", confidence=0.9,
        ))
        db.add(Quote(
            normalized_sku="cement portland|bag", unit_price=110.0,
            source_kind="quote", confidence=0.8,
        ))
        db.commit()
        hit = resolve_price(db, "cement portland|bag")
        assert hit.source == "memory"
        assert hit.price == 95.0
        assert hit.status == "PRICED"

    def test_stale_memory_is_provisional(self, db):
        from app.services.pipeline import resolve_price
        db.add(PriceMemory(
            normalized_sku="old sku", last_confirmed_price=50.0,
            as_of=date.today() - timedelta(days=400), confidence=0.6,
        ))
        db.commit()
        hit = resolve_price(db, "old sku")
        assert hit.status == "PROVISIONAL"

    def test_quote_used_when_no_memory(self, db):
        from app.services.pipeline import resolve_price
        db.add(Quote(
            normalized_sku="sand river|m3", unit_price=320.0,
            source_kind="quote", quote_date=date.today(), confidence=0.85,
        ))
        db.commit()
        hit = resolve_price(db, "sand river|m3")
        assert hit.source == "quote"
        assert hit.status == "PRICED"
        assert hit.price == 320.0

    def test_expired_quote_skipped(self, db):
        from app.services.pipeline import resolve_price
        db.add(Quote(
            normalized_sku="expired sku", unit_price=10.0, source_kind="quote",
            quote_date=date.today() - timedelta(days=60),
            expiry_date=date.today() - timedelta(days=10),
        ))
        db.commit()
        assert resolve_price(db, "expired sku").status == "UNKNOWN"

    def test_osint_marked_provisional(self, db):
        from app.services.pipeline import resolve_price
        db.add(Quote(
            normalized_sku="osint sku", unit_price=77.0,
            source_kind="osint", source_ref="https://example.na/price", confidence=0.4,
        ))
        db.commit()
        hit = resolve_price(db, "osint sku")
        assert hit.source == "osint"
        assert hit.status == "PROVISIONAL"

    def test_quote_preferred_over_catalog_and_osint(self, db):
        from app.services.pipeline import resolve_price
        db.add(Quote(normalized_sku="multi", unit_price=30.0, source_kind="osint"))
        db.add(Quote(normalized_sku="multi", unit_price=20.0, source_kind="catalog"))
        db.add(Quote(normalized_sku="multi", unit_price=10.0, source_kind="quote"))
        db.commit()
        hit = resolve_price(db, "multi")
        assert hit.source == "quote"
        assert hit.price == 10.0


class TestPriceSearchStage:
    def test_marks_unknown_and_suggests_rfq(self, db, client, auth_headers, tender_id, boq_document, supplier_id):
        from app.services.pipeline import create_job, run_job
        run_job(db, create_job(db, uuid.UUID(tender_id), "extract_boq").id)
        run_job(db, create_job(db, uuid.UUID(tender_id), "match_suppliers").id)
        result = run_job(db, create_job(db, uuid.UUID(tender_id), "price_search").id)
        assert result["unknown"] == 4
        assert result["priced"] == 0
        assert len(result["rfq_suggestions"]) == 4

    def test_prices_from_memory(self, db, client, auth_headers, tender_id, boq_document):
        from app.services.pipeline import create_job, run_job, normalized_sku
        run_job(db, create_job(db, uuid.UUID(tender_id), "extract_boq").id)
        item = db.query(BoqItem).filter(BoqItem.tender_id == uuid.UUID(tender_id)).first()
        db.add(PriceMemory(
            normalized_sku=normalized_sku(item.description),
            last_confirmed_price=88.5, as_of=date.today(), confidence=0.9,
        ))
        db.commit()
        result = run_job(db, create_job(db, uuid.UUID(tender_id), "price_search").id)
        assert result["priced"] == 1
        assert result["unknown"] == 3
        db.refresh(item)
        assert float(item.unit_price) == 88.5
        assert item.status == "PRICED"
        assert item.total_price is not None

    def test_provisional_marks_not_verified(self, db, client, auth_headers, tender_id, boq_document):
        from app.services.pipeline import create_job, run_job, normalized_sku
        run_job(db, create_job(db, uuid.UUID(tender_id), "extract_boq").id)
        item = db.query(BoqItem).filter(BoqItem.tender_id == uuid.UUID(tender_id)).first()
        db.add(Quote(
            normalized_sku=normalized_sku(item.description),
            unit_price=42.0, source_kind="osint", confidence=0.3,
        ))
        db.commit()
        result = run_job(db, create_job(db, uuid.UUID(tender_id), "price_search").id)
        assert result["provisional"] == 1
        db.refresh(item)
        assert item.status == "NOT_VERIFIED"

    def test_records_price_evidence(self, db, client, auth_headers, tender_id, boq_document):
        from app.services.pipeline import create_job, run_job, normalized_sku
        run_job(db, create_job(db, uuid.UUID(tender_id), "extract_boq").id)
        item = db.query(BoqItem).filter(BoqItem.tender_id == uuid.UUID(tender_id)).first()
        db.add(PriceMemory(
            normalized_sku=normalized_sku(item.description),
            last_confirmed_price=10.0, as_of=date.today(),
        ))
        db.commit()
        run_job(db, create_job(db, uuid.UUID(tender_id), "price_search").id)
        ev = db.query(Evidence).filter(Evidence.field == "unit_price").all()
        assert len(ev) == 1
        assert "memory" in ev[0].snippet


# ---------------------------------------------------------------------------
# Full pipeline + approval
# ---------------------------------------------------------------------------

class TestFullPipeline:
    def test_run_pipeline_end_to_end(self, db, client, auth_headers, tender_id, boq_document, supplier_id):
        from app.services.pipeline import trigger_pipeline, run_pipeline, pipeline_status
        trigger_pipeline(db, uuid.UUID(tender_id))
        result = run_pipeline(db, uuid.UUID(tender_id))
        assert result["executed"] == len(TRIGGER_STAGES)
        assert all(s["status"] == "completed" for s in result["stages"])
        status = pipeline_status(db, uuid.UUID(tender_id))
        assert status["overall_status"] == "completed"
        assert status["progress_percent"] == 100.0

    def test_status_not_started(self, db, client, auth_headers, tender_id):
        from app.services.pipeline import pipeline_status
        status = pipeline_status(db, uuid.UUID(tender_id))
        assert status["overall_status"] == "not_started"
        assert status["total_jobs"] == 0


class TestApproval:
    def test_blocked_without_report(self, db, client, auth_headers, tender_id):
        from app.services.pipeline import approval_blockers
        blockers = approval_blockers(db, uuid.UUID(tender_id))
        assert blockers[0]["code"] == "NO_REPORT"

    def test_approve_without_report_raises(self, db, client, auth_headers, tender_id):
        from app.services.pipeline import approve_report
        with pytest.raises(ValueError):
            approve_report(db, uuid.UUID(tender_id), uuid.uuid4())

    def test_blocked_by_unknown_prices(self, db, client, auth_headers, tender_id, boq_document):
        from app.services.pipeline import trigger_pipeline, run_pipeline, approve_report
        trigger_pipeline(db, uuid.UUID(tender_id))
        run_pipeline(db, uuid.UUID(tender_id))
        result = approve_report(db, uuid.UUID(tender_id), uuid.uuid4())
        assert result["approved"] is False
        assert any(b["code"] == "UNKNOWN_PRICE" for b in result["blockers"])

    def test_force_overrides_blockers(self, db, client, auth_headers, tender_id, boq_document):
        from app.services.pipeline import trigger_pipeline, run_pipeline, approve_report
        trigger_pipeline(db, uuid.UUID(tender_id))
        run_pipeline(db, uuid.UUID(tender_id))
        result = approve_report(db, uuid.UUID(tender_id), uuid.uuid4(), force=True)
        assert result["approved"] is True
        assert result["forced"] is True

    def test_approves_when_all_priced(self, db, client, auth_headers, tender_id):
        from app.services.pipeline import create_job, run_job, approve_report
        db.add(BoqItem(
            tender_id=uuid.UUID(tender_id), description="Cement bags",
            quantity=10, unit_price=100.0, total_price=1000.0, status="PRICED",
        ))
        db.commit()
        run_job(db, create_job(db, uuid.UUID(tender_id), "report_generate").id)
        result = approve_report(db, uuid.UUID(tender_id), uuid.uuid4())
        assert result["approved"] is True
        assert result["tender_status"] == "DRAFT_APPROVED"


# ---------------------------------------------------------------------------
# API endpoints
# ---------------------------------------------------------------------------

class TestPipelineAPI:
    def test_trigger_requires_auth(self, client, tender_id):
        resp = client.post(f"/api/v1/tenders/{tender_id}/pipeline/trigger")
        assert resp.status_code == 401

    def test_status_requires_auth(self, client, tender_id):
        resp = client.get(f"/api/v1/tenders/{tender_id}/pipeline/status")
        assert resp.status_code == 401

    def test_report_requires_auth(self, client, tender_id):
        resp = client.get(f"/api/v1/tenders/{tender_id}/pipeline/report")
        assert resp.status_code == 401

    def test_approve_requires_auth(self, client, tender_id):
        resp = client.post(f"/api/v1/tenders/{tender_id}/pipeline/approve")
        assert resp.status_code == 401

    def test_unknown_tender_404(self, client, auth_headers):
        resp = client.get(f"/api/v1/tenders/{uuid.uuid4()}/pipeline/status", headers=auth_headers)
        assert resp.status_code == 404

    def test_trigger_returns_202(self, client, auth_headers, tender_id, boq_document, supplier_id):
        resp = client.post(
            f"/api/v1/tenders/{tender_id}/pipeline/trigger",
            json={"run_now": True},
            headers=auth_headers,
        )
        assert resp.status_code == 202
        data = resp.json()
        assert len(data["enqueued"]) == len(TRIGGER_STAGES)
        assert data["execution"]["executed"] == len(TRIGGER_STAGES)
        assert data["status"]["overall_status"] == "completed"

    def test_trigger_without_running(self, client, auth_headers, tender_id, boq_document):
        resp = client.post(
            f"/api/v1/tenders/{tender_id}/pipeline/trigger",
            json={"run_now": False},
            headers=auth_headers,
        )
        assert resp.status_code == 202
        assert resp.json()["execution"] is None
        assert resp.json()["status"]["overall_status"] == "pending"

    def test_status_after_trigger(self, client, auth_headers, tender_id, boq_document):
        client.post(f"/api/v1/tenders/{tender_id}/pipeline/trigger", json={"run_now": True}, headers=auth_headers)
        resp = client.get(f"/api/v1/tenders/{tender_id}/pipeline/status", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_jobs"] == len(TRIGGER_STAGES)
        assert {s["stage"] for s in data["stages"]} == set(TRIGGER_STAGES)

    def test_report_404_before_trigger(self, client, auth_headers, tender_id):
        resp = client.get(f"/api/v1/tenders/{tender_id}/pipeline/report", headers=auth_headers)
        assert resp.status_code == 404

    def test_report_after_pipeline(self, client, auth_headers, tender_id, boq_document):
        client.post(f"/api/v1/tenders/{tender_id}/pipeline/trigger", json={"run_now": True}, headers=auth_headers)
        resp = client.get(f"/api/v1/tenders/{tender_id}/pipeline/report", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "DRAFT"
        assert data["unknown_count"] == 4
        assert "boq" in data["report"]
        assert data["blockers"]

    def test_approve_blocked_returns_payload(self, client, auth_headers, tender_id, boq_document):
        client.post(f"/api/v1/tenders/{tender_id}/pipeline/trigger", json={"run_now": True}, headers=auth_headers)
        resp = client.post(f"/api/v1/tenders/{tender_id}/pipeline/approve", json={}, headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["approved"] is False
        assert any(b["code"] == "UNKNOWN_PRICE" for b in data["blockers"])

    def test_approve_force(self, client, auth_headers, tender_id, boq_document):
        client.post(f"/api/v1/tenders/{tender_id}/pipeline/trigger", json={"run_now": True}, headers=auth_headers)
        resp = client.post(
            f"/api/v1/tenders/{tender_id}/pipeline/approve",
            json={"force": True, "notes": "Accepted with RFQ pending"},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["approved"] is True

    def test_approve_404_without_report(self, client, auth_headers, tender_id):
        resp = client.post(f"/api/v1/tenders/{tender_id}/pipeline/approve", json={}, headers=auth_headers)
        assert resp.status_code == 404

    def test_rerun_single_job(self, client, auth_headers, tender_id, boq_document):
        trig = client.post(
            f"/api/v1/tenders/{tender_id}/pipeline/trigger",
            json={"run_now": False}, headers=auth_headers,
        ).json()
        job = [j for j in trig["enqueued"] if j["stage"] == "extract_boq"][0]
        resp = client.post(
            f"/api/v1/tenders/{tender_id}/pipeline/jobs/{job['id']}/run",
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["result"]["items_created"] == 4

    def test_rerun_unknown_job_404(self, client, auth_headers, tender_id):
        resp = client.post(
            f"/api/v1/tenders/{tender_id}/pipeline/jobs/{uuid.uuid4()}/run",
            headers=auth_headers,
        )
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Model sanity
# ---------------------------------------------------------------------------

class TestModels:
    def test_stage_lists(self):
        assert "av_scan" in PIPELINE_STAGES
        assert "av_scan" not in TRIGGER_STAGES
        assert set(TRIGGER_STAGES).issubset(set(PIPELINE_STAGES))

    def test_pipeline_job_defaults(self, db, client, auth_headers, tender_id):
        job = PipelineJob(tender_id=uuid.UUID(tender_id), stage="ocr_process")
        db.add(job)
        db.commit()
        db.refresh(job)
        assert job.status == "pending"
        assert job.attempts == 0

    def test_price_memory_sku_unique(self, db):
        from sqlalchemy.exc import IntegrityError
        db.add(PriceMemory(normalized_sku="dup sku", last_confirmed_price=1.0))
        db.commit()
        db.add(PriceMemory(normalized_sku="dup sku", last_confirmed_price=2.0))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

    def test_quote_defaults(self, db):
        q = Quote(normalized_sku="x", unit_price=5.0)
        db.add(q)
        db.commit()
        db.refresh(q)
        assert q.currency == "NAD"
        assert q.source_kind == "quote"

    def test_evidence_requires_field(self, db, client, auth_headers, tender_id):
        ev = Evidence(tender_id=uuid.UUID(tender_id), field="closing_date", value="2026-12-31")
        db.add(ev)
        db.commit()
        db.refresh(ev)
        assert float(ev.confidence) == 0.5

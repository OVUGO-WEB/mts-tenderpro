"""
Tests for the AI Tender Assistant (§42, §43)

Covers:
  - Context gathering (tender + portfolio)
  - Evidence / citation construction
  - Intent classification
  - Suggestion generation
  - Deterministic answer formatting per intent
  - Provider priority (BYOK → env → free tier → none)
  - LLM message building and narration fallback
  - API endpoints (ask, suggestions, context, provider, capabilities, legacy aliases)
"""
from __future__ import annotations

import base64
import uuid
from datetime import date, timedelta
from unittest.mock import patch

import pytest

from app.services import ai_assistant as aia


# ---------------------------------------------------------------------------
# Fixtures — seed a realistic tender
# ---------------------------------------------------------------------------

@pytest.fixture
def seeded_tender(client, auth_headers, tender_id):
    """Tender with BoQ items (one unpriced), a compliance requirement and a document."""
    client.post(
        f"/api/v1/tenders/{tender_id}/boq",
        json={"item_number": "1.1", "description": "Steel pipe 50mm", "unit": "m",
              "quantity": 100, "unit_price": 250.0},
        headers=auth_headers,
    )
    client.post(
        f"/api/v1/tenders/{tender_id}/boq",
        json={"item_number": "1.2", "description": "Copper fitting", "unit": "ea",
              "quantity": 40},
        headers=auth_headers,
    )
    return tender_id


def _seed_db_tender(db, owner_id, company_id=None, **kw):
    from app.models.tender import Tender
    t = Tender(
        id=uuid.uuid4(),
        owner_id=owner_id,
        company_id=company_id,
        tender_number=kw.get("tender_number", "SVC-2026-900"),
        title=kw.get("title", "Supply of Plumbing Materials"),
        procuring_entity="Ministry of Works",
        closing_date=kw.get("closing_date", date.today() + timedelta(days=10)),
        estimated_value=kw.get("estimated_value", 500000),
        status=kw.get("status", "REVIEWING"),
    )
    db.add(t)
    db.commit()
    db.refresh(t)
    return t


def _seed_user(db):
    from app.models.user import User
    u = User(
        id=uuid.uuid4(),
        email=f"svc-{uuid.uuid4().hex[:8]}@test.na",
        hashed_password="x",
        full_name="Service Test",
        role="owner",
        is_active=True,
    )
    db.add(u)
    db.commit()
    return u


# ---------------------------------------------------------------------------
# Intent classification
# ---------------------------------------------------------------------------

class TestIntentClassification:
    @pytest.mark.parametrize("question,expected", [
        ("What's missing?", "missing"),
        ("Should we bid on this?", "bid_decision"),
        ("Which items aren't priced?", "unpriced"),
        ("Who should I contact?", "suppliers"),
        ("What's the risk?", "risk"),
        ("Which certificates are expiring?", "compliance"),
        ("How long until closing?", "deadline"),
        ("Which documents still need OCR?", "documents"),
        ("What changed in the addenda?", "addenda"),
        ("What can you do?", "capabilities"),
    ])
    def test_known_intents(self, question, expected):
        assert aia.classify_intent(question) == expected

    def test_empty_question_is_unknown(self):
        assert aia.classify_intent("") == "unknown"
        assert aia.classify_intent(None) == "unknown"

    def test_gibberish_is_unknown(self):
        assert aia.classify_intent("qwertyuiop zxcvbnm") == "unknown"

    def test_case_insensitive(self):
        assert aia.classify_intent("WHAT'S MISSING?") == "missing"

    def test_every_intent_is_declared(self):
        for question in ["what's missing", "should we bid", "unpriced", "supplier",
                         "risk", "compliance", "deadline", "document", "price",
                         "addendum", "help", "zzz"]:
            assert aia.classify_intent(question) in aia.INTENTS


# ---------------------------------------------------------------------------
# Context gathering
# ---------------------------------------------------------------------------

class TestContextGathering:
    def test_tender_context_shape(self, db):
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        ctx = aia.gather_tender_context(db, tender)
        for key in ("tender", "boq", "compliance", "documents", "certificates",
                    "suppliers", "addenda"):
            assert key in ctx

    def test_tender_context_core_fields(self, db):
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id, tender_number="ABC-1")
        ctx = aia.gather_tender_context(db, tender)
        assert ctx["tender"]["tender_number"] == "ABC-1"
        assert ctx["tender"]["status"] == "REVIEWING"
        assert ctx["tender"]["days_until_closing"] == 10

    def test_boq_split_priced_unpriced(self, db):
        from app.models.tender import BoqItem
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        db.add(BoqItem(tender_id=tender.id, description="A", unit_price=100, total_price=100))
        db.add(BoqItem(tender_id=tender.id, description="B"))
        db.commit()
        ctx = aia.gather_tender_context(db, tender)
        assert ctx["boq"]["total_items"] == 2
        assert ctx["boq"]["priced_items"] == 1
        assert ctx["boq"]["unpriced_items"] == 1
        assert ctx["boq"]["subtotal_excl_vat"] == 100.0

    def test_compliance_gaps_detected(self, db):
        from app.models.compliance import ComplianceRequirement
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        db.add(ComplianceRequirement(tender_id=tender.id, requirement="Tax Clearance Certificate",
                                     mandatory=True, source_page=4))
        db.commit()
        ctx = aia.gather_tender_context(db, tender)
        assert ctx["compliance"]["gap_count"] == 1
        assert ctx["compliance"]["gaps"][0]["status"] == "MISSING"
        assert ctx["compliance"]["mandatory_gaps"][0]["source_page"] == 4

    def test_portfolio_context(self, db):
        user = _seed_user(db)
        _seed_db_tender(db, user.id, closing_date=date.today() + timedelta(days=3))
        ctx = aia.gather_portfolio_context(db, user.id)
        assert ctx["tender"] is None
        assert ctx["portfolio"]["active_tenders"] == 1
        assert len(ctx["portfolio"]["closing_within_7_days"]) == 1

    def test_build_context_selects_scope(self, db):
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        assert aia.build_context(db, tender.id, user.id)["scope"] == "tender"
        assert aia.build_context(db, None, user.id)["scope"] == "portfolio"

    def test_build_context_rbac_other_owner(self, db):
        user_a = _seed_user(db)
        user_b = _seed_user(db)
        tender = _seed_db_tender(db, user_a.id)
        ctx = aia.build_context(db, tender.id, user_b.id)
        assert ctx["error"] == "TENDER_NOT_FOUND"

    def test_get_tender_bad_uuid(self, db):
        user = _seed_user(db)
        assert aia.get_tender(db, "not-a-uuid", user.id) is None


# ---------------------------------------------------------------------------
# Evidence
# ---------------------------------------------------------------------------

class TestEvidence:
    def test_citation_to_dict(self):
        c = aia.Citation(field="f", value="v", source="s", confidence=0.8,
                         document="doc.pdf", page=2, section="3.1")
        d = c.to_dict()
        assert d == {"field": "f", "value": "v", "source": "s", "confidence": 0.8,
                     "document": "doc.pdf", "page": 2, "section": "3.1"}

    def test_evidence_from_tender_context(self, db):
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        cites = aia.build_evidence(aia.gather_tender_context(db, tender))
        fields = {c.field for c in cites}
        assert "tender.status" in fields
        assert "compliance.gap_count" in fields
        assert "boq.unpriced_items" in fields

    def test_evidence_from_portfolio_context(self, db):
        user = _seed_user(db)
        cites = aia.build_evidence(aia.gather_portfolio_context(db, user.id))
        assert {c.field for c in cites} == {"portfolio.active_tenders", "portfolio.unpriced_boq_items"}

    def test_compliance_gap_citation_carries_page(self, db):
        from app.models.compliance import ComplianceRequirement
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        db.add(ComplianceRequirement(tender_id=tender.id, requirement="BIPA Good Standing",
                                     mandatory=True, source_page=7, source_section="Annex B"))
        db.commit()
        cites = aia.build_evidence(aia.gather_tender_context(db, tender))
        gap = next(c for c in cites if c.field == "compliance.requirement")
        assert gap.page == 7 and gap.section == "Annex B"


# ---------------------------------------------------------------------------
# Suggestions
# ---------------------------------------------------------------------------

class TestSuggestions:
    def test_suggestions_capped_at_six(self, db):
        from app.models.compliance import ComplianceRequirement
        from app.models.tender import BoqItem
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id, closing_date=date.today() + timedelta(days=2))
        db.add(ComplianceRequirement(tender_id=tender.id, requirement="Tax Clearance"))
        db.add(BoqItem(tender_id=tender.id, description="X"))
        db.commit()
        s = aia.generate_suggestions(aia.gather_tender_context(db, tender))
        assert 0 < len(s) <= 6

    def test_suggestion_shape(self, db):
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        for s in aia.generate_suggestions(aia.gather_tender_context(db, tender)):
            assert set(s) == {"question", "reason"}

    def test_compliance_gap_drives_whats_missing(self, db):
        from app.models.compliance import ComplianceRequirement
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        db.add(ComplianceRequirement(tender_id=tender.id, requirement="VAT Certificate"))
        db.commit()
        qs = [s["question"] for s in aia.generate_suggestions(aia.gather_tender_context(db, tender))]
        assert "What's missing?" in qs

    def test_unpriced_drives_pricing_suggestion(self, db):
        from app.models.tender import BoqItem
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        db.add(BoqItem(tender_id=tender.id, description="Unpriced thing"))
        db.commit()
        qs = [s["question"] for s in aia.generate_suggestions(aia.gather_tender_context(db, tender))]
        assert "Which items aren't priced?" in qs

    def test_no_bid_decision_suggests_should_we_bid(self, db):
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        qs = [s["question"] for s in aia.generate_suggestions(aia.gather_tender_context(db, tender))]
        assert "Should we bid?" in qs

    def test_portfolio_suggestions(self, db):
        user = _seed_user(db)
        _seed_db_tender(db, user.id, closing_date=date.today() + timedelta(days=1))
        qs = [s["question"] for s in aia.generate_suggestions(aia.gather_portfolio_context(db, user.id))]
        assert "What tenders are closing this week?" in qs

    def test_suggestions_are_unique(self, db):
        from app.models.tender import BoqItem
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        db.add(BoqItem(tender_id=tender.id, description="X"))
        db.commit()
        qs = [s["question"] for s in aia.generate_suggestions(aia.gather_tender_context(db, tender))]
        assert len(qs) == len(set(qs))


# ---------------------------------------------------------------------------
# Answer composition
# ---------------------------------------------------------------------------

class TestAnswerComposition:
    def test_missing_lists_compliance_gap(self, db):
        from app.models.compliance import ComplianceRequirement
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        db.add(ComplianceRequirement(tender_id=tender.id, requirement="Tax Clearance Certificate",
                                     mandatory=True))
        db.commit()
        ctx = aia.gather_tender_context(db, tender)
        text, status, conf = aia.compose_answer(db, "missing", ctx, tender)
        assert "Tax Clearance Certificate" in text
        assert status == "VERIFIED"
        assert conf >= aia.CONFIDENCE_THRESHOLD

    def test_missing_with_no_data_is_unknown(self, db):
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        ctx = aia.gather_tender_context(db, tender)
        text, status, conf = aia.compose_answer(db, "missing", ctx, tender)
        assert status == "UNKNOWN"
        assert conf < aia.CONFIDENCE_THRESHOLD
        assert "UNKNOWN" in text

    def test_unpriced_lists_items(self, db):
        from app.models.tender import BoqItem
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        db.add(BoqItem(tender_id=tender.id, item_number="2.1", description="Copper fitting",
                       quantity=40, unit="ea", source_page=12))
        db.commit()
        ctx = aia.gather_tender_context(db, tender)
        text, status, _ = aia.compose_answer(db, "unpriced", ctx, tender)
        assert "Copper fitting" in text and "p.12" in text
        assert status == "VERIFIED"

    def test_unpriced_never_invents_price(self, db):
        from app.models.tender import BoqItem
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        db.add(BoqItem(tender_id=tender.id, description="Mystery item"))
        db.commit()
        ctx = aia.gather_tender_context(db, tender)
        text, _, _ = aia.compose_answer(db, "unpriced", ctx, tender)
        assert "never invented" in text.lower()

    def test_pricing_incomplete_is_requires_review(self, db):
        from app.models.tender import BoqItem
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        db.add(BoqItem(tender_id=tender.id, description="A", unit_price=10, total_price=10))
        db.add(BoqItem(tender_id=tender.id, description="B"))
        db.commit()
        ctx = aia.gather_tender_context(db, tender)
        text, status, _ = aia.compose_answer(db, "pricing", ctx, tender)
        assert status == "REQUIRES_REVIEW"
        assert "INCOMPLETE" in text

    def test_deadline_answer(self, db):
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id, closing_date=date.today() + timedelta(days=5))
        ctx = aia.gather_tender_context(db, tender)
        text, status, _ = aia.compose_answer(db, "deadline", ctx, tender)
        assert "5 day(s) remaining" in text
        assert "Africa/Windhoek" in text
        assert status == "VERIFIED"

    def test_deadline_unknown_without_closing_date(self, db):
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id, closing_date=None)
        ctx = aia.gather_tender_context(db, tender)
        _, status, conf = aia.compose_answer(db, "deadline", ctx, tender)
        assert status == "UNKNOWN" and conf < aia.CONFIDENCE_THRESHOLD

    def test_bid_decision_flags_mandatory_blocker(self, db):
        from app.models.compliance import ComplianceRequirement
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        db.add(ComplianceRequirement(tender_id=tender.id, requirement="BIPA Registration",
                                     mandatory=True))
        db.commit()
        ctx = aia.gather_tender_context(db, tender)
        text, _, _ = aia.compose_answer(db, "bid_decision", ctx, tender)
        assert "Blocker" in text and "BIPA Registration" in text
        assert "Human approval" in text

    def test_documents_unknown_when_none(self, db):
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        ctx = aia.gather_tender_context(db, tender)
        _, status, _ = aia.compose_answer(db, "documents", ctx, tender)
        assert status == "UNKNOWN"

    def test_suppliers_unknown_when_none(self, db):
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        ctx = aia.gather_tender_context(db, tender)
        _, status, _ = aia.compose_answer(db, "suppliers", ctx, tender)
        assert status == "UNKNOWN"

    def test_risk_uses_deterministic_engine(self, db):
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        ctx = aia.gather_tender_context(db, tender)
        text, status, _ = aia.compose_answer(db, "risk", ctx, tender)
        assert "Overall risk" in text or status == "UNKNOWN"

    def test_compliance_includes_namibia_baseline_when_empty(self, db):
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        ctx = aia.gather_tender_context(db, tender)
        text, status, _ = aia.compose_answer(db, "compliance", ctx, tender)
        assert status == "UNKNOWN"
        assert "Tax Clearance" in text

    def test_capabilities_answer(self, db):
        user = _seed_user(db)
        ctx = aia.gather_portfolio_context(db, user.id)
        text, status, conf = aia.compose_answer(db, "capabilities", ctx, None)
        assert status == "VERIFIED" and conf > 0.9
        assert aia.SUPPORT_PHONE in text

    def test_unknown_intent_offers_suggestions(self, db):
        user = _seed_user(db)
        ctx = aia.gather_portfolio_context(db, user.id)
        text, status, conf = aia.compose_answer(db, "unknown", ctx, None)
        assert status == "UNKNOWN" and conf < aia.CONFIDENCE_THRESHOLD
        assert "could not map" in text


# ---------------------------------------------------------------------------
# Provider priority
# ---------------------------------------------------------------------------

class TestProviderPriority:
    def test_no_provider_returns_unavailable(self, db, monkeypatch):
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
        p = aia.resolve_provider(db)
        assert p["source"] == "none"
        assert p["available"] is False
        assert "setup_hint" in p

    def test_env_openai_key_used(self, db, monkeypatch):
        monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
        monkeypatch.setenv("OPENAI_API_KEY", "sk-test-env-key")
        p = aia.resolve_provider(db)
        assert p["source"] == "env"
        assert p["kind"] == "openai"
        assert p["available"] is True

    def test_free_tier_used_when_no_env_openai(self, db, monkeypatch):
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        monkeypatch.setenv("OPENCODE_API_KEY", "oc-free-key")
        p = aia.resolve_provider(db)
        assert p["source"] == "free_tier"
        assert p["available"] is True

    def test_byok_beats_env(self, db, monkeypatch):
        from app.core.secrets import seal_secret
        from app.models.providers import AIProvider, Secret
        monkeypatch.setenv("MASTER_KEY", base64.b64encode(b"x" * 32).decode())
        monkeypatch.setenv("OPENAI_API_KEY", "sk-env")
        ct, iv, ver = seal_secret("sk-byok-key")
        secret = Secret(name="openai:byok", enc_payload=base64.b64encode(ct).decode(),
                        iv=base64.b64encode(iv).decode(), version=ver)
        db.add(secret)
        db.flush()
        db.add(AIProvider(name="My OpenAI", kind="openai", model="gpt-4o-mini",
                          secret_id=secret.id, is_default=True, is_active=True))
        db.commit()
        p = aia.resolve_provider(db)
        assert p["source"] == "byok"
        assert p["api_key"] == "sk-byok-key"
        assert p["model"] == "gpt-4o-mini"

    def test_inactive_byok_falls_through(self, db, monkeypatch):
        from app.core.secrets import seal_secret
        from app.models.providers import AIProvider, Secret
        monkeypatch.setenv("MASTER_KEY", base64.b64encode(b"x" * 32).decode())
        monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
        monkeypatch.setenv("OPENAI_API_KEY", "sk-env")
        ct, iv, ver = seal_secret("sk-off")
        secret = Secret(name="s", enc_payload=base64.b64encode(ct).decode(),
                        iv=base64.b64encode(iv).decode(), version=ver)
        db.add(secret)
        db.flush()
        db.add(AIProvider(name="Off", kind="openai", secret_id=secret.id,
                          is_default=True, is_active=False))
        db.commit()
        assert aia.resolve_provider(db)["source"] == "env"

    def test_byok_without_key_falls_through(self, db, monkeypatch):
        from app.models.providers import AIProvider
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
        db.add(AIProvider(name="Keyless", kind="ollama", is_default=True, is_active=True))
        db.commit()
        assert aia.resolve_provider(db)["source"] == "none"

    def test_provider_status_never_leaks_key(self, db, monkeypatch):
        monkeypatch.setenv("OPENAI_API_KEY", "sk-super-secret")
        status = aia.provider_status(db)
        assert "api_key" not in status
        assert "sk-super-secret" not in str(status)

    def test_system_prompt_default(self, db):
        assert aia.get_system_prompt(db) == aia.SYSTEM_PROMPT

    def test_system_prompt_db_override(self, db):
        from app.models.providers import AIPrompt
        db.add(AIPrompt(name="custom", content="CUSTOM PROMPT", is_default=True))
        db.commit()
        assert aia.get_system_prompt(db) == "CUSTOM PROMPT"


# ---------------------------------------------------------------------------
# LLM layer
# ---------------------------------------------------------------------------

class TestLLMLayer:
    def test_build_llm_messages_structure(self, db):
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        ctx = aia.gather_tender_context(db, tender)
        cites = aia.build_evidence(ctx)
        msgs = aia.build_llm_messages(aia.SYSTEM_PROMPT, "What's missing?", ctx, "det answer", cites)
        assert msgs[0]["role"] == "system"
        assert msgs[1]["role"] == "user"
        assert "det answer" in msgs[1]["content"]
        assert "Do not perform arithmetic" in msgs[1]["content"]

    def test_call_llm_without_provider_returns_none(self):
        assert aia.call_llm({"available": False, "api_key": None}, []) is None

    def test_call_llm_disabled_by_env(self, monkeypatch):
        monkeypatch.setenv("DISABLE_AI_OUTBOUND", "true")
        provider = {"available": True, "api_key": "k", "kind": "openai"}
        assert aia.call_llm(provider, []) is None

    def test_call_llm_network_error_returns_none(self, monkeypatch):
        monkeypatch.delenv("DISABLE_AI_OUTBOUND", raising=False)
        provider = {"available": True, "api_key": "k", "kind": "openai",
                    "base_url": "https://example.invalid/v1", "model": "m"}
        with patch("httpx.post", side_effect=RuntimeError("boom")):
            assert aia.call_llm(provider, [{"role": "user", "content": "hi"}]) is None

    def test_ask_uses_llm_narration_when_available(self, db, monkeypatch):
        from app.models.compliance import ComplianceRequirement
        monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        db.add(ComplianceRequirement(tender_id=tender.id, requirement="Tax Clearance"))
        db.commit()
        with patch.object(aia, "call_llm", return_value="NARRATED ANSWER"):
            result = aia.ask_assistant(db, user, tender.id, "What's missing?")
        assert result["answer"] == "NARRATED ANSWER"
        assert result["provider"] == "env"

    def test_ask_falls_back_to_deterministic_on_llm_failure(self, db, monkeypatch):
        from app.models.compliance import ComplianceRequirement
        monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        db.add(ComplianceRequirement(tender_id=tender.id, requirement="Tax Clearance"))
        db.commit()
        with patch.object(aia, "call_llm", return_value=None):
            result = aia.ask_assistant(db, user, tender.id, "What's missing?")
        assert "Tax Clearance" in result["answer"]
        assert "deterministic" in result["provider"]

    def test_use_llm_false_skips_provider(self, db, monkeypatch):
        monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        with patch.object(aia, "call_llm") as m:
            aia.ask_assistant(db, user, tender.id, "What's missing?", use_llm=False)
        m.assert_not_called()


# ---------------------------------------------------------------------------
# ask_assistant end-to-end (service level)
# ---------------------------------------------------------------------------

class TestAskAssistant:
    def test_answer_shape(self, db, monkeypatch):
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        r = aia.ask_assistant(db, user, tender.id, "How long until closing?")
        for key in ("answer", "intent", "status", "confidence", "citations",
                    "sources", "follow_ups", "fallback", "provider", "rule"):
            assert key in r
        assert r["currency"] == "NAD"
        assert r["timezone"] == "Africa/Windhoek"

    def test_empty_question(self, db):
        user = _seed_user(db)
        r = aia.ask_assistant(db, user, None, "   ")
        assert r["intent"] == "unknown"
        assert r["confidence"] == 0.0
        assert r["follow_ups"]

    def test_tender_not_found(self, db):
        user = _seed_user(db)
        r = aia.ask_assistant(db, user, str(uuid.uuid4()), "What's missing?")
        assert "not found" in r["answer"].lower()
        assert r["status"] == "UNKNOWN"

    def test_low_confidence_appends_phone_fallback(self, db, monkeypatch):
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        r = aia.ask_assistant(db, user, tender.id, "What's missing?")
        assert r["fallback"] is True
        assert aia.SUPPORT_PHONE in r["answer"]
        assert r["support_phone"] == aia.SUPPORT_PHONE

    def test_high_confidence_no_fallback(self, db, monkeypatch):
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id, closing_date=date.today() + timedelta(days=4))
        r = aia.ask_assistant(db, user, tender.id, "How long until closing?")
        assert r["fallback"] is False
        assert r["support_phone"] is None

    def test_citations_present_for_tender_question(self, db, monkeypatch):
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        r = aia.ask_assistant(db, user, tender.id, "How long until closing?")
        assert len(r["citations"]) > 0
        assert r["citations"] == r["sources"]

    def test_portfolio_question_without_tender(self, db, monkeypatch):
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
        user = _seed_user(db)
        _seed_db_tender(db, user.id, closing_date=date.today() + timedelta(days=2))
        r = aia.ask_assistant(db, user, None, "What tenders are closing this week?")
        assert r["tender_id"] is None
        assert r["status"] == "VERIFIED"

    def test_follow_ups_exclude_asked_question(self, db, monkeypatch):
        from app.models.compliance import ComplianceRequirement
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
        user = _seed_user(db)
        tender = _seed_db_tender(db, user.id)
        db.add(ComplianceRequirement(tender_id=tender.id, requirement="Tax Clearance"))
        db.commit()
        r = aia.ask_assistant(db, user, tender.id, "What's missing?")
        assert "What's missing?" not in r["follow_ups"]


# ---------------------------------------------------------------------------
# API endpoints
# ---------------------------------------------------------------------------

class TestAskEndpoint:
    def test_requires_auth(self, client):
        assert client.post("/api/v1/assistant/ask", json={"question": "hi"}).status_code == 401

    def test_ask_with_tender(self, client, auth_headers, seeded_tender):
        r = client.post("/api/v1/assistant/ask",
                        json={"question": "Which items aren't priced?", "tender_id": seeded_tender},
                        headers=auth_headers)
        assert r.status_code == 200
        data = r.json()
        assert data["intent"] == "unpriced"
        assert data["tender_id"] == seeded_tender

    def test_ask_without_tender(self, client, auth_headers):
        r = client.post("/api/v1/assistant/ask", json={"question": "What can you do?"},
                        headers=auth_headers)
        assert r.status_code == 200
        assert r.json()["intent"] == "capabilities"

    def test_ask_unknown_tender_404_style_answer(self, client, auth_headers):
        r = client.post("/api/v1/assistant/ask",
                        json={"question": "What's missing?", "tender_id": str(uuid.uuid4())},
                        headers=auth_headers)
        assert r.status_code == 200
        assert r.json()["status"] == "UNKNOWN"

    def test_ask_rejects_oversized_question(self, client, auth_headers):
        r = client.post("/api/v1/assistant/ask", json={"question": "x" * 5000},
                        headers=auth_headers)
        assert r.status_code == 422

    def test_response_never_contains_api_key(self, client, auth_headers, seeded_tender, monkeypatch):
        monkeypatch.setenv("OPENAI_API_KEY", "sk-leak-canary")
        r = client.post("/api/v1/assistant/ask",
                        json={"question": "What's missing?", "tender_id": seeded_tender,
                              "use_llm": False},
                        headers=auth_headers)
        assert "sk-leak-canary" not in r.text


class TestSuggestionsEndpoint:
    def test_requires_auth(self, client, tender_id):
        assert client.get(f"/api/v1/assistant/suggestions/{tender_id}").status_code == 401

    def test_returns_suggestions(self, client, auth_headers, seeded_tender):
        r = client.get(f"/api/v1/assistant/suggestions/{seeded_tender}", headers=auth_headers)
        assert r.status_code == 200
        data = r.json()
        assert data["scope"] == "tender"
        assert len(data["suggestions"]) > 0
        assert "question" in data["suggestions"][0]

    def test_portfolio_alias(self, client, auth_headers):
        r = client.get("/api/v1/assistant/suggestions/portfolio", headers=auth_headers)
        assert r.status_code == 200
        assert r.json()["scope"] == "portfolio"

    def test_404_for_unknown_tender(self, client, auth_headers):
        r = client.get(f"/api/v1/assistant/suggestions/{uuid.uuid4()}", headers=auth_headers)
        assert r.status_code == 404


class TestContextEndpoint:
    def test_requires_auth(self, client, tender_id):
        assert client.get(f"/api/v1/assistant/context/{tender_id}").status_code == 401

    def test_returns_full_context(self, client, auth_headers, seeded_tender):
        r = client.get(f"/api/v1/assistant/context/{seeded_tender}", headers=auth_headers)
        assert r.status_code == 200
        data = r.json()
        assert data["scope"] == "tender"
        assert data["boq"]["total_items"] == 2
        assert data["boq"]["unpriced_items"] == 1

    def test_portfolio_context(self, client, auth_headers, seeded_tender):
        r = client.get("/api/v1/assistant/context/none", headers=auth_headers)
        assert r.status_code == 200
        assert r.json()["portfolio"]["active_tenders"] >= 1

    def test_404_for_unknown_tender(self, client, auth_headers):
        r = client.get(f"/api/v1/assistant/context/{uuid.uuid4()}", headers=auth_headers)
        assert r.status_code == 404


class TestProviderAndCapabilitiesEndpoints:
    def test_provider_endpoint(self, client, auth_headers):
        r = client.get("/api/v1/assistant/provider", headers=auth_headers)
        assert r.status_code == 200
        body = r.json()
        assert "source" in body and "available" in body
        assert "api_key" not in body

    def test_capabilities_endpoint(self, client, auth_headers):
        r = client.get("/api/v1/assistant/capabilities", headers=auth_headers)
        assert r.status_code == 200
        data = r.json()
        assert data["confidence_threshold"] == aia.CONFIDENCE_THRESHOLD
        assert data["support_phone"] == aia.SUPPORT_PHONE
        assert "DISCOVERED" in data["lifecycle"]
        assert any("BIPA" in x for x in data["namibia_requirements"])

    def test_capabilities_requires_auth(self, client):
        assert client.get("/api/v1/assistant/capabilities").status_code == 401


class TestLegacyAliases:
    def test_legacy_ask(self, client, auth_headers, seeded_tender):
        r = client.post("/api/v1/ai/ask",
                        json={"question": "What's missing?", "tender_id": seeded_tender},
                        headers=auth_headers)
        assert r.status_code == 200
        data = r.json()
        assert "evidence" in data
        assert data["evidence"] == data["citations"]

    def test_legacy_capabilities(self, client, auth_headers):
        r = client.get("/api/v1/ai/capabilities", headers=auth_headers)
        assert r.status_code == 200
        assert "intents" in r.json()

"""
Tests for AI Support Concierge (models, RAG retrieval, routes)

Covers:
  - Tokenisation and TF-IDF-like scoring
  - Company-scoped retrieval (RBAC)
  - Confidence threshold + fallback with support phone
  - NDJSON streaming contract (delta / meta / final)
  - Thread history, feedback, health
"""
from __future__ import annotations

import json
import uuid

import pytest

from app.core.support_prompt import (
    FALLBACK_MESSAGE,
    SUPPORT_CONFIDENCE_THRESHOLD,
    SUPPORT_PHONE,
    SUPPORT_SYSTEM_PROMPT,
)
from app.models.support import SupportArticle, SupportFeedback, SupportMessage, SupportThread


ONBOARDING = (
    "To onboard a new company in TenderPro, open Companies and click New Company. "
    "Capture the registered name, BIPA registration number and VAT number. "
    "Upload the Good Standing tax certificate and Social Security certificate. "
    "Onboarding activation takes two business days after the invoice is paid."
)

LOGISTICS = (
    "The landed cost engine converts a supplier cost into a tender price. "
    "Open the tender and select the Logistics tab. "
    "Costs flow supplier cost, landed cost, risk adjusted, overheads, margin, VAT, tender price. "
    "All amounts are in NAD and calculated deterministically in code."
)


def _seed(db, company_scope=None):
    a = SupportArticle(
        title="Company Onboarding Guide",
        url="/docs/onboarding",
        content=ONBOARDING,
        company_scope=company_scope,
    )
    b = SupportArticle(
        title="Landed Cost and Logistics",
        url="/docs/logistics",
        content=LOGISTICS,
    )
    db.add_all([a, b])
    db.commit()
    return a, b


def _read_ndjson(resp):
    lines = [l for l in resp.text.splitlines() if l.strip()]
    return [json.loads(l) for l in lines]


# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------

class TestSupportPrompt:
    def test_contains_support_phone(self):
        assert SUPPORT_PHONE == "+264816928097"
        assert SUPPORT_PHONE in SUPPORT_SYSTEM_PROMPT

    def test_namibia_defaults(self):
        assert "NAD" in SUPPORT_SYSTEM_PROMPT
        assert "Africa/Windhoek" in SUPPORT_SYSTEM_PROMPT

    def test_never_invent_rule(self):
        assert "NEVER INVENT" in SUPPORT_SYSTEM_PROMPT
        assert "ALWAYS CITE" in SUPPORT_SYSTEM_PROMPT
        assert "RESPECT RBAC" in SUPPORT_SYSTEM_PROMPT

    def test_threshold(self):
        assert SUPPORT_CONFIDENCE_THRESHOLD == 0.65
        assert str(SUPPORT_CONFIDENCE_THRESHOLD) in SUPPORT_SYSTEM_PROMPT


# ---------------------------------------------------------------------------
# Retrieval
# ---------------------------------------------------------------------------

class TestRetrieval:
    def test_tokenize_drops_stopwords(self):
        from app.services.support_rag import tokenize
        toks = tokenize("How do I onboard a new company?")
        assert "onboard" in toks
        assert "company" in toks
        assert "how" not in toks
        assert "a" not in toks

    def test_retrieve_ranks_relevant_article_first(self, db):
        from app.services.support_rag import retrieve_articles
        _seed(db)
        results = retrieve_articles(db, "how do I onboard a new company")
        assert results
        assert results[0]["title"] == "Company Onboarding Guide"
        assert results[0]["score"] == 1.0

    def test_retrieve_empty_query(self, db):
        from app.services.support_rag import retrieve_articles
        _seed(db)
        assert retrieve_articles(db, "the and of") == []

    def test_retrieve_no_match(self, db):
        from app.services.support_rag import retrieve_articles
        _seed(db)
        assert retrieve_articles(db, "quantum helicopter zebra") == []

    def test_company_scoped_article_hidden_from_anonymous(self, db):
        from app.services.support_rag import retrieve_articles
        cid = uuid.uuid4()
        db.add(SupportArticle(
            title="Private Runbook",
            url="/docs/private",
            content="Secret internal escalation runbook for widget calibration.",
            company_scope=cid,
        ))
        db.commit()
        assert retrieve_articles(db, "escalation runbook widget calibration") == []

    def test_company_scoped_article_visible_to_owner(self, db):
        from app.services.support_rag import retrieve_articles
        cid = uuid.uuid4()
        db.add(SupportArticle(
            title="Private Runbook",
            url="/docs/private",
            content="Secret internal escalation runbook for widget calibration.",
            company_scope=cid,
        ))
        db.commit()
        results = retrieve_articles(db, "escalation runbook widget calibration", company_id=cid)
        assert len(results) == 1
        assert results[0]["title"] == "Private Runbook"


# ---------------------------------------------------------------------------
# Answering
# ---------------------------------------------------------------------------

class TestAnswerQuestion:
    def test_confident_answer_has_sources(self, db):
        from app.services.support_rag import answer_question
        _seed(db)
        answer, conf, sources, fallback = answer_question(
            db, "how do I onboard a new company with BIPA registration"
        )
        assert fallback is False
        assert conf >= SUPPORT_CONFIDENCE_THRESHOLD
        assert sources
        assert sources[0]["href"] == "/docs/onboarding"
        assert "onboard" in answer.lower()

    def test_unknown_question_falls_back(self, db):
        from app.services.support_rag import answer_question
        _seed(db)
        answer, conf, sources, fallback = answer_question(db, "what is the capital of Peru")
        assert fallback is True
        assert sources == []
        assert SUPPORT_PHONE in answer
        assert answer == FALLBACK_MESSAGE

    def test_empty_kb_falls_back(self, db):
        from app.services.support_rag import answer_question
        answer, conf, sources, fallback = answer_question(db, "how do I onboard a company")
        assert fallback is True
        assert conf == 0.0
        assert SUPPORT_PHONE in answer


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

class TestSupportRoutes:
    def test_health_empty_kb(self, client):
        r = client.get("/api/v1/support/health")
        assert r.status_code == 200
        body = r.json()
        assert body["available"] is False
        assert body["status"] == "degraded"
        assert body["support_phone"] == SUPPORT_PHONE

    def test_health_with_articles(self, client, db):
        _seed(db)
        r = client.get("/api/v1/support/health")
        assert r.status_code == 200
        body = r.json()
        assert body["available"] is True
        assert body["articles"] == 2

    def test_stream_ndjson_contract(self, client, db):
        _seed(db)
        r = client.post("/api/v1/support/messages", json={
            "message": "how do I onboard a new company with BIPA registration"
        })
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("application/x-ndjson")

        events = _read_ndjson(r)
        types = [e["type"] for e in events]
        assert types[-2] == "meta"
        assert types[-1] == "final"
        assert "delta" in types

        text = "".join(e["text"] for e in events if e["type"] == "delta")
        assert "onboard" in text.lower()

        meta = events[-2]["meta"]
        assert meta["confidence"] >= SUPPORT_CONFIDENCE_THRESHOLD
        assert meta["thread_id"]

        final = events[-1]
        assert final["fallback"] is False
        assert final["sources"][0]["title"] == "Company Onboarding Guide"

    def test_stream_fallback_includes_phone(self, client, db):
        _seed(db)
        r = client.post("/api/v1/support/messages", json={"message": "capital of Peru please"})
        assert r.status_code == 200
        events = _read_ndjson(r)
        final = events[-1]
        assert final["fallback"] is True
        assert final["sources"] == []
        assert final["support_phone"] == SUPPORT_PHONE

    def test_message_validation_rejects_empty(self, client):
        r = client.post("/api/v1/support/messages", json={"message": ""})
        assert r.status_code == 422

    def test_invalid_thread_id(self, client, db):
        _seed(db)
        r = client.post("/api/v1/support/messages", json={
            "message": "how do I onboard", "thread_id": "not-a-uuid"
        })
        assert r.status_code == 422

    def test_missing_thread_404(self, client, db):
        _seed(db)
        r = client.post("/api/v1/support/messages", json={
            "message": "how do I onboard", "thread_id": str(uuid.uuid4())
        })
        assert r.status_code == 404

    def test_thread_history_and_continuation(self, client, db):
        _seed(db)
        r1 = client.post("/api/v1/support/messages", json={
            "message": "how do I onboard a new company"
        })
        tid = r1.headers["X-Thread-Id"]

        r2 = client.post("/api/v1/support/messages", json={
            "message": "how does the landed cost engine work", "thread_id": tid
        })
        assert r2.headers["X-Thread-Id"] == tid

        h = client.get(f"/api/v1/support/threads/{tid}/messages")
        assert h.status_code == 200
        body = h.json()
        assert body["total"] == 4
        assert [m["role"] for m in body["messages"]] == [
            "user", "assistant", "user", "assistant"
        ]
        assert body["title"].startswith("how do I onboard")

    def test_thread_history_404(self, client):
        r = client.get(f"/api/v1/support/threads/{uuid.uuid4()}/messages")
        assert r.status_code == 404

    def test_feedback_up_then_update_to_down(self, client, db):
        _seed(db)
        r = client.post("/api/v1/support/messages", json={
            "message": "how do I onboard a new company"
        })
        tid = r.headers["X-Thread-Id"]
        mid = r.headers["X-Message-Id"]

        f1 = client.post("/api/v1/support/feedback", json={
            "thread_id": tid, "message_id": mid, "vote": "up"
        })
        assert f1.status_code == 201
        assert f1.json()["vote"] == "up"
        assert f1.json()["updated"] is False

        f2 = client.post("/api/v1/support/feedback", json={
            "thread_id": tid, "message_id": mid, "vote": "down"
        })
        assert f2.json()["vote"] == "down"
        assert f2.json()["updated"] is True
        assert db.query(SupportFeedback).count() == 1

    def test_feedback_rejects_bad_vote(self, client, db):
        _seed(db)
        r = client.post("/api/v1/support/messages", json={"message": "how do I onboard"})
        f = client.post("/api/v1/support/feedback", json={
            "thread_id": r.headers["X-Thread-Id"],
            "message_id": r.headers["X-Message-Id"],
            "vote": "sideways",
        })
        assert f.status_code == 422

    def test_feedback_message_not_in_thread(self, client, db):
        _seed(db)
        r = client.post("/api/v1/support/messages", json={"message": "how do I onboard"})
        f = client.post("/api/v1/support/feedback", json={
            "thread_id": r.headers["X-Thread-Id"],
            "message_id": str(uuid.uuid4()),
            "vote": "up",
        })
        assert f.status_code == 404


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

class TestPersistence:
    def test_message_persists_sources_and_confidence(self, client, db):
        _seed(db)
        r = client.post("/api/v1/support/messages", json={
            "message": "how do I onboard a new company with BIPA registration"
        })
        mid = uuid.UUID(r.headers["X-Message-Id"])
        msg = db.query(SupportMessage).filter(SupportMessage.id == mid).first()
        assert msg is not None
        assert msg.role == "assistant"
        assert msg.fallback is False
        assert msg.confidence >= SUPPORT_CONFIDENCE_THRESHOLD
        assert json.loads(msg.sources)[0]["href"] == "/docs/onboarding"

    def test_thread_cascade_delete(self, client, db):
        _seed(db)
        r = client.post("/api/v1/support/messages", json={"message": "how do I onboard"})
        tid = uuid.UUID(r.headers["X-Thread-Id"])
        thread = db.query(SupportThread).filter(SupportThread.id == tid).first()
        db.delete(thread)
        db.commit()
        assert db.query(SupportMessage).filter(SupportMessage.thread_id == tid).count() == 0

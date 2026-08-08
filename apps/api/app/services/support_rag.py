"""
Support RAG Retrieval — DEVELOPMENT PROVIDER (keyword/TF-IDF scoring, no pgvector)

Retrieval strategy:
  1. Tokenise the query, drop stopwords and short tokens.
  2. Candidate-fetch articles with SQL ILIKE (scoped by company_scope for RBAC).
  3. Score candidates with a TF-IDF-like weighting in Python:
       score = sum over terms of (tf_normalised * idf * field_weight)
     Title matches weigh more than body matches; exact phrase match gets a bonus.
  4. Build an extractive answer from the best-matching passages and derive a confidence.

Swap point: replace `_score_articles` with a vector search (pgvector / embedding provider)
once SupportChunk.embedding is populated. The public API stays the same.
"""
from __future__ import annotations

import math
import re
import uuid
from typing import Any

from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..core.support_prompt import FALLBACK_MESSAGE, SUPPORT_CONFIDENCE_THRESHOLD
from ..models.support import SupportArticle

RETRIEVAL_PROVIDER = "keyword-tfidf (DEVELOPMENT PROVIDER)"

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "but", "by", "can", "do", "does", "for",
    "from", "how", "i", "if", "in", "is", "it", "me", "my", "of", "on", "or", "the",
    "to", "was", "what", "when", "where", "which", "who", "why", "will", "with", "you",
    "your", "get", "got", "there", "this", "that", "we", "us", "our", "please", "need",
}

_TITLE_WEIGHT = 3.0
_BODY_WEIGHT = 1.0
_PHRASE_BONUS = 2.5
_CANDIDATE_LIMIT = 200


def tokenize(text: str) -> list[str]:
    """Lowercase word tokens, stopwords and 1-char tokens removed."""
    raw = re.findall(r"[a-z0-9]+", (text or "").lower())
    return [t for t in raw if len(t) > 1 and t not in _STOPWORDS]


def _candidate_articles(
    db: Session, terms: list[str], company_id: uuid.UUID | None, cap: int = _CANDIDATE_LIMIT
) -> list[SupportArticle]:
    """Fetch scope-filtered candidates using SQL ILIKE on title/content."""
    q = db.query(SupportArticle)

    # RBAC scoping: global articles (null scope) + this company's articles only.
    if company_id is not None:
        q = q.filter(
            or_(
                SupportArticle.company_scope.is_(None),
                SupportArticle.company_scope == company_id,
            )
        )
    else:
        q = q.filter(SupportArticle.company_scope.is_(None))

    if terms:
        clauses = []
        for t in terms:
            pattern = f"%{t}%"
            clauses.append(SupportArticle.title.ilike(pattern))
            clauses.append(SupportArticle.content.ilike(pattern))
        q = q.filter(or_(*clauses))

    return q.limit(cap).all()


def _score_articles(
    articles: list[SupportArticle], terms: list[str], query: str
) -> list[tuple[SupportArticle, float]]:
    """TF-IDF-like scoring. Returns (article, raw_score) sorted descending."""
    if not articles or not terms:
        return []

    n_docs = len(articles)
    doc_tokens: dict[uuid.UUID, tuple[list[str], list[str]]] = {}
    for a in articles:
        doc_tokens[a.id] = (tokenize(a.title), tokenize(a.content))

    # Document frequency per term (title + body counted once per doc).
    df: dict[str, int] = {}
    for title_toks, body_toks in doc_tokens.values():
        present = set(title_toks) | set(body_toks)
        for t in terms:
            if t in present:
                df[t] = df.get(t, 0) + 1

    phrase = (query or "").lower().strip()
    scored: list[tuple[SupportArticle, float]] = []

    for a in articles:
        title_toks, body_toks = doc_tokens[a.id]
        body_len = max(len(body_toks), 1)
        title_len = max(len(title_toks), 1)
        score = 0.0

        for t in terms:
            idf = math.log(1 + (n_docs / (1 + df.get(t, 0))))
            tf_title = title_toks.count(t) / title_len
            tf_body = body_toks.count(t) / body_len
            score += idf * (_TITLE_WEIGHT * tf_title + _BODY_WEIGHT * tf_body)

        if len(phrase) > 8:
            haystack = f"{a.title} {a.content}".lower()
            if phrase in haystack:
                score += _PHRASE_BONUS

        if score > 0:
            scored.append((a, score))

    scored.sort(key=lambda x: x[1], reverse=True)
    return scored


def _coverage(article: SupportArticle, terms: list[str]) -> float:
    """Fraction of query terms present in the article (0..1)."""
    if not terms:
        return 0.0
    haystack = f"{article.title} {article.content}".lower()
    hits = sum(1 for t in terms if t in haystack)
    return hits / len(terms)


def retrieve_articles(
    db: Session,
    query: str,
    company_id: uuid.UUID | None = None,
    limit: int = 6,
) -> list[dict[str, Any]]:
    """Retrieve the most relevant support articles for a query.

    Returns a list of dicts: {id, title, url, content, score, coverage}
    Score is normalised to 0..1 relative to the best match.
    """
    terms = tokenize(query)
    if not terms:
        return []

    candidates = _candidate_articles(db, terms, company_id)
    scored = _score_articles(candidates, terms, query)
    if not scored:
        return []

    top = scored[: max(limit, 1)]
    best = top[0][1] or 1.0

    return [
        {
            "id": str(a.id),
            "title": a.title,
            "url": a.url,
            "content": a.content,
            "score": round(raw / best, 4),
            "coverage": round(_coverage(a, terms), 4),
        }
        for a, raw in top
    ]


def _extract_passage(content: str, terms: list[str], max_chars: int = 700) -> str:
    """Pick the most term-dense window of the article as the answer body."""
    text = re.sub(r"\s+", " ", content or "").strip()
    if len(text) <= max_chars:
        return text

    sentences = re.split(r"(?<=[.!?])\s+", text)
    best_start, best_hits = 0, -1
    for i in range(len(sentences)):
        window, j = "", i
        while j < len(sentences) and len(window) + len(sentences[j]) + 1 <= max_chars:
            window += sentences[j] + " "
            j += 1
        low = window.lower()
        hits = sum(low.count(t) for t in terms)
        if hits > best_hits:
            best_hits, best_start = hits, i

    window, j = "", best_start
    while j < len(sentences) and len(window) + len(sentences[j]) + 1 <= max_chars:
        window += sentences[j] + " "
        j += 1
    return window.strip()


def compute_confidence(results: list[dict[str, Any]], terms: list[str]) -> float:
    """Derive answer confidence from retrieval quality.

    Blends top-result term coverage, score separation from the runner-up, and
    the absolute number of query terms matched. Range 0..0.95.
    """
    if not results or not terms:
        return 0.0

    top = results[0]
    coverage = float(top.get("coverage", 0.0))

    # Separation: how much better the top hit is than the second.
    if len(results) > 1:
        separation = max(0.0, top["score"] - results[1]["score"])
    else:
        separation = 0.35

    # Short queries with a single matched term are inherently less certain.
    depth = min(len(terms), 4) / 4.0

    raw = (0.60 * coverage) + (0.25 * min(separation * 2, 1.0)) + (0.15 * depth)
    return round(min(raw, 0.95), 4)


def answer_question(
    db: Session,
    query: str,
    company_id: uuid.UUID | None = None,
) -> tuple[str, float, list[dict[str, str]], bool]:
    """Answer a support question from the knowledge base.

    Returns (answer, confidence, sources, fallback).
    Never invents: below the confidence threshold it returns the human-handoff fallback
    with no sources attached.
    """
    terms = tokenize(query)
    results = retrieve_articles(db, query, company_id=company_id, limit=6)
    confidence = compute_confidence(results, terms)

    if not results or confidence < SUPPORT_CONFIDENCE_THRESHOLD:
        return FALLBACK_MESSAGE, confidence, [], True

    top = results[0]
    passage = _extract_passage(top["content"], terms)

    # Cite the top hit plus any close-scoring supporting articles.
    sources = [
        {"title": r["title"], "href": r["url"]}
        for r in results
        if r["score"] >= 0.4
    ][:3]

    answer = passage if passage else top["content"][:700]
    return answer, confidence, sources, False


def support_health(db: Session) -> dict[str, Any]:
    """Report whether the support knowledge base can serve answers."""
    try:
        article_count = db.query(SupportArticle).count()
    except Exception as e:  # table missing / db down
        return {
            "status": "unavailable",
            "available": False,
            "articles": 0,
            "provider": RETRIEVAL_PROVIDER,
            "error": str(e),
        }

    return {
        "status": "ok" if article_count > 0 else "degraded",
        "available": article_count > 0,
        "articles": article_count,
        "provider": RETRIEVAL_PROVIDER,
        "confidence_threshold": SUPPORT_CONFIDENCE_THRESHOLD,
    }

"""
Tender Discovery Provider (DISCOVER stage)

Fetches tender listings from configured Namibian procurement portals, filters
them with per-source rules, persists new items, matches them against keyword
watchlists and raises notifications.

Parsing strategy (no hard third-party requirement):
  1. selectolax  (fastest)  - used when installed
  2. BeautifulSoup          - used when installed
  3. stdlib html.parser     - always available fallback

Business rules honoured (SS57):
  - Never invent tender information. Only fields actually present in the
    listing are stored; everything else stays NULL for the human to fill.
  - Every discovered item keeps its source URL + raw payload (traceability).
  - Fetch errors are surfaced (last_status=ERROR + DiscoveryLog), never silent.
"""
from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urljoin, urlparse

from sqlalchemy.orm import Session

DEFAULT_TIMEOUT = 20.0
USER_AGENT = "MTS-TenderPro-Discovery/1.0 (+Namibia; private procurement tool)"

_SOURCES_PATH = Path(__file__).resolve().parent.parent / "data" / "discovery_sources.yaml"

DEFAULT_DATE_FORMATS = [
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%Y-%m-%d",
    "%d %B %Y",
    "%d %b %Y",
    "%B %d, %Y",
    "%d/%m/%y",
    "%d-%m-%y",
]


# ---------------------------------------------------------------------------
# Anchor extraction
# ---------------------------------------------------------------------------

@dataclass
class Anchor:
    href: str
    text: str
    context: str = ""


class _AnchorParser(HTMLParser):
    """Stdlib fallback: collects <a href> + inner text + nearby row text."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.anchors: list[Anchor] = []
        self._stack: list[dict[str, Any]] = []
        self._text_buffer: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            href = dict(attrs).get("href") or ""
            self._stack.append({"href": href, "parts": []})

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._stack:
            frame = self._stack.pop()
            text = _collapse(" ".join(frame["parts"]))
            if frame["href"]:
                self.anchors.append(
                    Anchor(href=frame["href"], text=text, context=_collapse(" ".join(self._text_buffer[-12:])))
                )

    def handle_data(self, data: str) -> None:
        if not data.strip():
            return
        self._text_buffer.append(data.strip())
        for frame in self._stack:
            frame["parts"].append(data.strip())


def _collapse(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def extract_anchors(html: str, container: str | None = None, item_selector: str = "a") -> list[Anchor]:
    """Extract anchors from HTML using the best available parser."""
    if not html:
        return []

    # 1. selectolax
    try:
        from selectolax.parser import HTMLParser as SLParser  # type: ignore

        tree = SLParser(html)
        root = None
        if container:
            root = tree.css_first(container)
        root = root or tree.body or tree.root
        if root is None:
            return []
        nodes = root.css(item_selector or "a")
        out: list[Anchor] = []
        for node in nodes:
            anchors = [node] if node.tag == "a" else node.css("a")
            for a in anchors:
                href = a.attributes.get("href") or ""
                if not href:
                    continue
                parent_text = _collapse(node.text() if node is not a else a.text())
                out.append(Anchor(href=href, text=_collapse(a.text()), context=parent_text))
        return out
    except ImportError:
        pass
    except Exception:
        pass

    # 2. BeautifulSoup
    try:
        from bs4 import BeautifulSoup  # type: ignore

        soup = BeautifulSoup(html, "html.parser")
        root = soup.select_one(container) if container else None
        root = root or soup
        out = []
        for node in root.select(item_selector or "a"):
            anchors = [node] if node.name == "a" else node.find_all("a")
            for a in anchors:
                href = a.get("href") or ""
                if not href:
                    continue
                out.append(
                    Anchor(
                        href=href,
                        text=_collapse(a.get_text(" ")),
                        context=_collapse(node.get_text(" ")),
                    )
                )
        return out
    except ImportError:
        pass
    except Exception:
        pass

    # 3. stdlib
    parser = _AnchorParser()
    try:
        parser.feed(html)
        parser.close()
    except Exception:
        pass
    return parser.anchors


# ---------------------------------------------------------------------------
# Filters / extractors
# ---------------------------------------------------------------------------

def file_extension(url: str) -> str | None:
    """Return lowercase extension of the URL path, or None."""
    try:
        path = urlparse(url).path
    except Exception:
        path = url
    name = path.rsplit("/", 1)[-1]
    if "." not in name:
        return None
    ext = name.rsplit(".", 1)[-1].lower()
    if not ext or len(ext) > 5 or not ext.isalnum():
        return None
    return ext


def passes_link_filter(url: str, text: str, config: dict[str, Any]) -> bool:
    """Apply link_include_regex / link_exclude_regex / file_ext_allow."""
    include = config.get("link_include_regex")
    exclude = config.get("link_exclude_regex")
    allow = config.get("file_ext_allow")

    haystack = f"{url} {text}"

    if exclude:
        try:
            if re.search(exclude, haystack):
                return False
        except re.error:
            pass

    if include:
        try:
            if not re.search(include, haystack):
                return False
        except re.error:
            return False

    ext = file_extension(url)
    if allow:
        allow_lower = {str(e).lower().lstrip(".") for e in allow}
        if ext is not None and ext not in allow_lower:
            # An extension is present but not permitted (e.g. .jpg, .css)
            return False
    return True


def extract_date(text: str, config: dict[str, Any]) -> datetime | None:
    """Pull a date out of the row text using date_regex + date_formats."""
    pattern = config.get("date_regex")
    if not pattern or not text:
        return None
    try:
        match = re.search(pattern, text)
    except re.error:
        return None
    if not match:
        return None
    raw = (match.group(1) if match.groups() else match.group(0)).strip()
    formats = list(config.get("date_formats") or []) + DEFAULT_DATE_FORMATS
    normalised = re.sub(r"\s+", " ", raw)
    for fmt in formats:
        for candidate in (normalised, normalised.replace("-", "/"), normalised.replace("/", "-")):
            try:
                return datetime.strptime(candidate, fmt)
            except ValueError:
                continue
    return None


def extract_reference(text: str, config: dict[str, Any]) -> str | None:
    """Pull a tender reference number out of the row text."""
    pattern = config.get("reference_regex")
    if not pattern or not text:
        return None
    try:
        match = re.search(pattern, text)
    except re.error:
        return None
    if not match:
        return None
    return (match.group(1) if match.groups() else match.group(0)).strip()


# ---------------------------------------------------------------------------
# Source config
# ---------------------------------------------------------------------------

def load_source_definitions(path: Path | str | None = None) -> list[dict[str, Any]]:
    """Load the YAML source catalogue, merging `defaults` into each source."""
    import yaml

    target = Path(path) if path else _SOURCES_PATH
    if not target.exists():
        return []
    data = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
    defaults = data.get("defaults") or {}
    out: list[dict[str, Any]] = []
    for raw in data.get("sources") or []:
        cfg = {**defaults, **(raw.get("config") or {})}
        out.append(
            {
                "name": raw.get("name"),
                "entity": raw.get("entity"),
                "kind": raw.get("kind", "html"),
                "base_url": raw.get("base_url"),
                "notes": raw.get("notes"),
                "config": cfg,
            }
        )
    return [s for s in out if s["name"] and s["base_url"]]


def seed_sources(db: Session, path: Path | str | None = None) -> dict[str, int]:
    """Insert any source from the YAML catalogue that is not yet in the DB."""
    from ..models.discovery import DiscoverySource

    created = 0
    updated = 0
    for definition in load_source_definitions(path):
        existing = (
            db.query(DiscoverySource).filter(DiscoverySource.name == definition["name"]).first()
        )
        if existing:
            existing.base_url = definition["base_url"]
            existing.kind = definition["kind"]
            existing.entity = definition["entity"]
            existing.notes = definition["notes"]
            existing.config_json = json.dumps(definition["config"])
            updated += 1
            continue
        db.add(
            DiscoverySource(
                name=definition["name"],
                kind=definition["kind"],
                base_url=definition["base_url"],
                entity=definition["entity"],
                notes=definition["notes"],
                config_json=json.dumps(definition["config"]),
                last_status="NEVER_RUN",
                is_active=True,
            )
        )
        created += 1
    db.commit()
    return {"created": created, "updated": updated, "total": created + updated}


def source_config(source: Any) -> dict[str, Any]:
    raw = getattr(source, "config_json", None)
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except (ValueError, TypeError):
        return {}


# ---------------------------------------------------------------------------
# Fetching
# ---------------------------------------------------------------------------

def fetch_url(url: str, timeout: float = DEFAULT_TIMEOUT) -> str:
    """HTTP GET returning the response body as text. Raises on transport error."""
    import httpx

    with httpx.Client(
        timeout=timeout, follow_redirects=True, headers={"User-Agent": USER_AGENT}
    ) as client:
        response = client.get(url)
        response.raise_for_status()
        return response.text


def parse_listing(html: str, base_url: str, config: dict[str, Any]) -> list[dict[str, Any]]:
    """Turn a listing page into normalised discovered-tender dicts."""
    anchors = extract_anchors(
        html, container=config.get("container"), item_selector=config.get("item_selector") or "a"
    )
    min_len = int(config.get("min_title_length") or 0)

    seen: set[str] = set()
    items: list[dict[str, Any]] = []
    for anchor in anchors:
        href = (anchor.href or "").strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        absolute = urljoin(base_url, href)
        title = anchor.text or anchor.context
        if len(title) < min_len:
            continue
        if not passes_link_filter(absolute, title, config):
            continue
        if absolute in seen:
            continue
        seen.add(absolute)

        row_text = f"{anchor.text} {anchor.context}".strip()
        items.append(
            {
                "title": title[:1000],
                "url": absolute,
                "published_at": extract_date(row_text, config),
                "reference": (extract_reference(row_text, config) or None),
                "file_ext": file_extension(absolute),
                "raw": {"href": href, "text": anchor.text, "context": anchor.context},
            }
        )
    return items


def parse_api_payload(payload: Any, base_url: str, config: dict[str, Any]) -> list[dict[str, Any]]:
    """Normalise a JSON API response into discovered-tender dicts."""
    root_key = config.get("root_key")
    rows: Iterable[Any]
    if isinstance(payload, dict):
        rows = payload.get(root_key) if root_key else payload.get("items") or payload.get("data") or []
    elif isinstance(payload, list):
        rows = payload
    else:
        rows = []
    if not isinstance(rows, list):
        rows = []

    title_key = config.get("title_key", "title")
    url_key = config.get("url_key", "url")
    ref_key = config.get("reference_key", "reference")
    date_key = config.get("date_key", "published_at")

    items: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        title = _collapse(str(row.get(title_key) or ""))
        href = str(row.get(url_key) or "").strip()
        if not title or not href:
            continue
        absolute = urljoin(base_url, href)
        published = None
        raw_date = row.get(date_key)
        if raw_date:
            published = extract_date(str(raw_date), {**config, "date_regex": r"(.+)"})
        items.append(
            {
                "title": title[:1000],
                "url": absolute,
                "published_at": published,
                "reference": (str(row[ref_key]).strip() if row.get(ref_key) else None),
                "file_ext": file_extension(absolute),
                "raw": row,
            }
        )
    return items


def fetch_source(source: Any, timeout: float = DEFAULT_TIMEOUT) -> list[dict[str, Any]]:
    """Fetch and normalise all tender listings from a configured source.

    Returns a list of dicts: title, url, published_at, reference, file_ext, raw.
    Raises the underlying transport/parse error so the caller can log it.
    """
    config = source_config(source)
    base_url = getattr(source, "base_url", "") or ""
    kind = (getattr(source, "kind", "html") or "html").lower()

    body = fetch_url(base_url, timeout=timeout)
    if kind == "api":
        try:
            payload = json.loads(body)
        except ValueError as exc:
            raise ValueError(f"Source '{getattr(source, 'name', '?')}' returned non-JSON body") from exc
        return parse_api_payload(payload, base_url, config)
    return parse_listing(body, base_url, config)


# ---------------------------------------------------------------------------
# Watchlist matching
# ---------------------------------------------------------------------------

@dataclass
class WatchlistMatch:
    item: Any
    watchlist: Any
    keywords: list[str] = field(default_factory=list)
    score: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "discovered_tender_id": str(getattr(self.item, "id", "")),
            "title": getattr(self.item, "title", None),
            "url": getattr(self.item, "url", None),
            "watchlist_id": str(getattr(self.watchlist, "id", "")),
            "watchlist_name": getattr(self.watchlist, "name", None),
            "keywords": self.keywords,
            "score": round(self.score, 3),
        }


def _json_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except (ValueError, TypeError):
        return [k.strip() for k in str(raw).split(",") if k.strip()]
    if isinstance(parsed, list):
        return [str(k).strip() for k in parsed if str(k).strip()]
    if isinstance(parsed, str):
        return [parsed.strip()] if parsed.strip() else []
    return []


def keyword_hits(text: str, keywords: Iterable[str]) -> list[str]:
    """Case-insensitive whole-token-ish keyword search."""
    lowered = (text or "").lower()
    hits: list[str] = []
    for keyword in keywords:
        kw = str(keyword or "").strip().lower()
        if not kw:
            continue
        if re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", lowered) or kw in lowered:
            hits.append(str(keyword).strip())
    return hits


def score_match(item_text: str, hits: list[str], total_keywords: int) -> float:
    """Simple explainable score: coverage (0-1) weighted by hit count."""
    if not total_keywords or not hits:
        return 0.0
    coverage = len(hits) / total_keywords
    return round(min(1.0, coverage) * 100, 3)


def match_watchlists(db: Session, items: Iterable[Any]) -> list[WatchlistMatch]:
    """Match discovered tenders against every active watchlist.

    `items` may be DiscoveredTender rows or any object with title/reference/url.
    Persists matched_watchlist_ids + match_score on DiscoveredTender rows.
    """
    from ..models.discovery import Watchlist

    watchlists = db.query(Watchlist).filter(Watchlist.is_active == True).all()  # noqa: E712
    matches: list[WatchlistMatch] = []
    if not watchlists:
        return matches

    for item in items:
        text = " ".join(
            str(part)
            for part in (
                getattr(item, "title", "") or "",
                getattr(item, "reference", "") or "",
                getattr(item, "url", "") or "",
            )
        )
        matched_ids: list[str] = []
        best = 0.0
        for wl in watchlists:
            keywords = _json_list(wl.keywords_json)
            if not keywords:
                continue
            excluded = _json_list(getattr(wl, "exclude_keywords_json", None))
            if excluded and keyword_hits(text, excluded):
                continue
            hits = keyword_hits(text, keywords)
            if not hits:
                continue
            score = score_match(text, hits, len(keywords))
            matched_ids.append(str(wl.id))
            best = max(best, score)
            matches.append(WatchlistMatch(item=item, watchlist=wl, keywords=hits, score=score))

        if matched_ids and hasattr(item, "matched_watchlist_ids"):
            item.matched_watchlist_ids = json.dumps(matched_ids)
            item.match_score = best

    db.commit()
    return matches


# ---------------------------------------------------------------------------
# Notification
# ---------------------------------------------------------------------------

def notify_users(db: Session, matches: Iterable[WatchlistMatch]) -> int:
    """Create in-app notifications for watchlist matches. Returns count created."""
    from ..models.award import Notification
    from ..models.company import Company
    from ..models.user import User

    created = 0
    seen: set[tuple[str, str]] = set()

    for match in matches:
        wl = match.watchlist
        if not getattr(wl, "notify_instant", True):
            continue

        owner_id = getattr(wl, "owner_id", None)
        if owner_id is None and getattr(wl, "company_id", None):
            company = db.query(Company).filter(Company.id == wl.company_id).first()
            owner_id = getattr(company, "owner_id", None) if company else None
        if owner_id is None:
            owner = db.query(User).filter(User.is_active == True).first()  # noqa: E712
            owner_id = getattr(owner, "id", None) if owner else None
        if owner_id is None:
            continue

        key = (str(owner_id), str(getattr(match.item, "id", getattr(match.item, "url", ""))))
        if key in seen:
            continue
        seen.add(key)

        title = getattr(match.item, "title", "New tender")
        db.add(
            Notification(
                owner_id=owner_id,
                tender_id=None,
                type="DISCOVERY_MATCH",
                title=f"New tender match: {str(title)[:400]}",
                message=json.dumps(
                    {
                        "watchlist": getattr(wl, "name", None),
                        "keywords": match.keywords,
                        "score": match.score,
                        "url": getattr(match.item, "url", None),
                        "reference": getattr(match.item, "reference", None),
                    }
                ),
                channel="in_app",
            )
        )
        created += 1

    if created:
        db.commit()
    return created


# ---------------------------------------------------------------------------
# Run orchestration
# ---------------------------------------------------------------------------

def persist_items(db: Session, source: Any, items: list[dict[str, Any]]) -> list[Any]:
    """Insert items that are not already known for this source. Returns new rows."""
    from ..models.discovery import DiscoveredTender

    if not items:
        return []

    urls = [i["url"] for i in items]
    existing = {
        row.url
        for row in db.query(DiscoveredTender.url)
        .filter(DiscoveredTender.source_id == source.id, DiscoveredTender.url.in_(urls))
        .all()
    }

    new_rows: list[Any] = []
    for item in items:
        if item["url"] in existing:
            continue
        existing.add(item["url"])
        row = DiscoveredTender(
            source_id=source.id,
            title=item["title"],
            url=item["url"],
            published_at=item.get("published_at"),
            reference=item.get("reference"),
            file_ext=item.get("file_ext"),
            raw_data_json=json.dumps(item.get("raw") or {}, default=str),
            status="new",
        )
        db.add(row)
        new_rows.append(row)

    if new_rows:
        db.commit()
        for row in new_rows:
            db.refresh(row)
    return new_rows


def run_source(db: Session, source: Any, timeout: float = DEFAULT_TIMEOUT) -> dict[str, Any]:
    """Fetch -> persist -> match -> notify -> log for a single source."""
    from ..models.discovery import DiscoveryLog

    started = time.perf_counter()
    errors: list[str] = []
    items: list[dict[str, Any]] = []
    new_rows: list[Any] = []
    matches: list[WatchlistMatch] = []
    notified = 0
    status = "OK"

    try:
        items = fetch_source(source, timeout=timeout)
        new_rows = persist_items(db, source, items)
        matches = match_watchlists(db, new_rows)
        notified = notify_users(db, matches)
    except Exception as exc:  # network, parse, DB - all surfaced, never silent
        status = "ERROR"
        errors.append(f"{type(exc).__name__}: {exc}")

    duration = round(time.perf_counter() - started, 3)

    source.last_fetch_at = datetime.utcnow()
    source.last_status = status
    source.last_error = errors[0] if errors else None
    source.last_items_found = len(items)

    log = DiscoveryLog(
        source_id=source.id,
        items_found=len(items),
        items_new=len(new_rows),
        items_matched=len({str(getattr(m.item, "id", "")) for m in matches}),
        notifications_sent=notified,
        status=status,
        errors_json=json.dumps(errors) if errors else None,
        duration_seconds=duration,
    )
    db.add(log)
    db.commit()

    return {
        "source_id": str(source.id),
        "source": source.name,
        "status": status,
        "items_found": len(items),
        "items_new": len(new_rows),
        "items_matched": log.items_matched,
        "notifications_sent": notified,
        "duration_seconds": duration,
        "errors": errors,
    }


def run_all(db: Session, timeout: float = DEFAULT_TIMEOUT) -> dict[str, Any]:
    """Run every active source sequentially."""
    from ..models.discovery import DiscoverySource

    sources = db.query(DiscoverySource).filter(DiscoverySource.is_active == True).all()  # noqa: E712
    results = [run_source(db, s, timeout=timeout) for s in sources]
    return {
        "sources_run": len(results),
        "items_found": sum(r["items_found"] for r in results),
        "items_new": sum(r["items_new"] for r in results),
        "notifications_sent": sum(r["notifications_sent"] for r in results),
        "errors": sum(1 for r in results if r["status"] == "ERROR"),
        "results": results,
    }

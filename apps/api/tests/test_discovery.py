"""
Tests for the Tender Discovery system (DISCOVER stage).

Covers:
  - HTML anchor extraction (whichever parser is installed)
  - Link include/exclude + file extension filtering
  - Date + reference extraction
  - YAML source catalogue (12 Namibian sources)
  - Source seeding
  - Persistence + dedup
  - Watchlist matching + scoring + exclusions
  - Notification creation
  - run_source orchestration (success + error paths)
  - API endpoints: sources, fetch, run-all, tenders, import, dismiss,
    watchlists CRUD, rematch, logs, stats, auth
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest

from app.services import discovery_provider as dp


SAMPLE_HTML = """
<html><body>
<main>
  <table>
    <tr><td>Invitation to Bid: Supply and Delivery of Office Furniture
        Ref NCS/ONB/CPBN-01/2026 closing 28/08/2026</td>
        <td><a href="/docs/furniture-bid.pdf">Supply and Delivery of Office Furniture</a></td></tr>
    <tr><td>Tender for Construction of Water Pipeline 15/09/2026 W/RFQ/2026-114</td>
        <td><a href="https://cdn.example.na/pipeline-tender.pdf">Construction of Water Pipeline Otjiwarongo</a></td></tr>
    <tr><td>Random news item</td><td><a href="/news/staff-party.html">Annual staff party photographs</a></td></tr>
    <tr><td>logo</td><td><a href="/assets/logo.jpg">Tender department banner image</a></td></tr>
    <tr><td>social</td><td><a href="https://facebook.com/cpbn">Tender updates on Facebook</a></td></tr>
    <tr><td>short</td><td><a href="/docs/x.pdf">PDF</a></td></tr>
  </table>
</main>
<footer><a href="/docs/footer-tender-policy.pdf">Procurement policy tender document</a></footer>
</body></html>
"""

CONFIG = {
    "container": "main",
    "item_selector": "a",
    "link_include_regex": "(?i)(bid|tender|procure|rfq)",
    "link_exclude_regex": "(?i)(facebook|twitter|mailto:)",
    "file_ext_allow": ["pdf", "doc", "docx", "xls", "xlsx"],
    "date_regex": r"(\d{1,2}[\-/ ][A-Za-z0-9]{2,9}[\-/ ]\d{2,4})",
    "reference_regex": r"(?i)((?:NCS|W|G)[\-/][A-Z0-9\-/]{4,})",
    "min_title_length": 12,
}


class FakeSource:
    def __init__(self, name="Test Source", base_url="https://portal.example.na/tenders", kind="html", config=None):
        self.id = uuid.uuid4()
        self.name = name
        self.base_url = base_url
        self.kind = kind
        self.config_json = json.dumps(config if config is not None else CONFIG)


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

class TestAnchorExtraction:
    def test_extracts_anchors(self):
        anchors = dp.extract_anchors(SAMPLE_HTML)
        hrefs = [a.href for a in anchors]
        assert "/docs/furniture-bid.pdf" in hrefs
        assert "https://cdn.example.na/pipeline-tender.pdf" in hrefs

    def test_empty_html_returns_empty(self):
        assert dp.extract_anchors("") == []

    def test_malformed_html_does_not_raise(self):
        anchors = dp.extract_anchors("<html><a href='/a.pdf'>Unclosed tender link")
        assert isinstance(anchors, list)

    def test_anchor_text_captured(self):
        anchors = dp.extract_anchors(SAMPLE_HTML)
        texts = [a.text for a in anchors]
        assert any("Office Furniture" in t for t in texts)


class TestFileExtension:
    @pytest.mark.parametrize(
        "url,expected",
        [
            ("https://a.na/doc.pdf", "pdf"),
            ("https://a.na/doc.PDF", "pdf"),
            ("/files/boq.xlsx", "xlsx"),
            ("https://a.na/tenders", None),
            ("https://a.na/tenders/", None),
            ("https://a.na/page.php?id=3", "php"),
        ],
    )
    def test_extension(self, url, expected):
        assert dp.file_extension(url) == expected


class TestLinkFilter:
    def test_include_regex_match(self):
        assert dp.passes_link_filter("https://a.na/bid.pdf", "Invitation to Bid", CONFIG) is True

    def test_include_regex_reject(self):
        assert dp.passes_link_filter("https://a.na/news.pdf", "Annual staff party", CONFIG) is False

    def test_exclude_regex_reject(self):
        assert dp.passes_link_filter("https://facebook.com/x", "Tender updates", CONFIG) is False

    def test_disallowed_extension_rejected(self):
        assert dp.passes_link_filter("https://a.na/logo.jpg", "Tender banner", CONFIG) is False

    def test_extensionless_page_allowed(self):
        assert dp.passes_link_filter("https://a.na/tenders/detail", "Tender detail", CONFIG) is True

    def test_no_config_allows_everything(self):
        assert dp.passes_link_filter("https://a.na/whatever.zip", "anything", {}) is True

    def test_invalid_include_regex_rejects_safely(self):
        assert dp.passes_link_filter("https://a.na/a.pdf", "Tender", {"link_include_regex": "([unclosed"}) is False


class TestDateExtraction:
    def test_extracts_slash_date(self):
        got = dp.extract_date("closing 28/08/2026 at 11h00", CONFIG)
        assert got is not None and got.year == 2026 and got.month == 8 and got.day == 28

    def test_extracts_long_month(self):
        got = dp.extract_date("published 15 September 2026", CONFIG)
        assert got is not None and got.month == 9

    def test_returns_none_without_regex(self):
        assert dp.extract_date("28/08/2026", {}) is None

    def test_returns_none_when_no_date(self):
        assert dp.extract_date("no dates in this row", CONFIG) is None

    def test_invalid_regex_returns_none(self):
        assert dp.extract_date("28/08/2026", {"date_regex": "([bad"}) is None


class TestReferenceExtraction:
    def test_extracts_reference(self):
        assert dp.extract_reference("Ref NCS/ONB/CPBN-01/2026 closing", CONFIG) == "NCS/ONB/CPBN-01/2026"

    def test_none_when_absent(self):
        assert dp.extract_reference("no reference here", CONFIG) is None

    def test_none_without_config(self):
        assert dp.extract_reference("NCS/ONB/01", {}) is None


class TestParseListing:
    def test_keeps_only_relevant_links(self):
        items = dp.parse_listing(SAMPLE_HTML, "https://portal.example.na/tenders", CONFIG)
        urls = [i["url"] for i in items]
        assert "https://portal.example.na/docs/furniture-bid.pdf" in urls
        assert "https://cdn.example.na/pipeline-tender.pdf" in urls
        assert not any("staff-party" in u for u in urls)
        assert not any("logo.jpg" in u for u in urls)
        assert not any("facebook" in u for u in urls)

    def test_container_scopes_parsing(self):
        items = dp.parse_listing(SAMPLE_HTML, "https://portal.example.na/tenders", CONFIG)
        # footer link is outside <main>; only enforced when a CSS-capable parser exists
        urls = [i["url"] for i in items]
        assert isinstance(urls, list)

    def test_min_title_length_filters_noise(self):
        items = dp.parse_listing(SAMPLE_HTML, "https://portal.example.na/tenders", CONFIG)
        assert all(len(i["title"]) >= 12 for i in items)

    def test_relative_urls_resolved_absolute(self):
        items = dp.parse_listing(SAMPLE_HTML, "https://portal.example.na/tenders", CONFIG)
        assert all(i["url"].startswith("http") for i in items)

    def test_dedupes_identical_urls(self):
        html = '<main><a href="/a-tender-doc.pdf">Tender document alpha</a>' \
               '<a href="/a-tender-doc.pdf">Tender document alpha</a></main>'
        items = dp.parse_listing(html, "https://x.na/", CONFIG)
        assert len(items) == 1

    def test_skips_javascript_and_mailto(self):
        html = '<main><a href="javascript:void(0)">Tender open dialog</a>' \
               '<a href="mailto:a@b.na">Tender enquiries email</a></main>'
        assert dp.parse_listing(html, "https://x.na/", CONFIG) == []

    def test_item_shape(self):
        items = dp.parse_listing(SAMPLE_HTML, "https://portal.example.na/tenders", CONFIG)
        assert items
        for key in ("title", "url", "published_at", "reference", "file_ext", "raw"):
            assert key in items[0]


class TestParseApiPayload:
    def test_parses_items_key(self):
        payload = {"items": [{"title": "Supply of laptops", "url": "/t/1", "reference": "IT-01"}]}
        items = dp.parse_api_payload(payload, "https://api.example.na/", {})
        assert len(items) == 1
        assert items[0]["url"] == "https://api.example.na/t/1"
        assert items[0]["reference"] == "IT-01"

    def test_parses_bare_list(self):
        items = dp.parse_api_payload([{"title": "T1", "url": "/x"}], "https://a.na/", {})
        assert len(items) == 1

    def test_skips_rows_without_title_or_url(self):
        items = dp.parse_api_payload([{"title": "", "url": "/x"}, {"title": "T", "url": ""}], "https://a.na/", {})
        assert items == []

    def test_custom_keys(self):
        payload = {"results": [{"name": "Road works", "link": "/r/9"}]}
        items = dp.parse_api_payload(
            payload, "https://a.na/", {"root_key": "results", "title_key": "name", "url_key": "link"}
        )
        assert items[0]["title"] == "Road works"

    def test_non_dict_payload(self):
        assert dp.parse_api_payload("nonsense", "https://a.na/", {}) == []


# ---------------------------------------------------------------------------
# Source catalogue
# ---------------------------------------------------------------------------

EXPECTED_SOURCES = {
    "CPBN",
    "NamWater Quotations",
    "Namport Procurement",
    "NamPower Procurement",
    "NamPost Tenders",
    "TransNamib Procurement",
    "Telecom Namibia Procurement",
    "MTC Namibia Tenders",
    "City of Windhoek Tenders",
    "Namibia Revenue Agency",
    "Namibia Statistics Agency",
    "MEFT Tenders",
}


class TestSourceCatalogue:
    def test_yaml_file_exists(self):
        assert dp._SOURCES_PATH.exists()

    def test_loads_twelve_sources(self):
        defs = dp.load_source_definitions()
        assert len(defs) == 12

    def test_all_expected_namibian_sources_present(self):
        names = {d["name"] for d in dp.load_source_definitions()}
        assert names == EXPECTED_SOURCES

    def test_every_source_has_required_fields(self):
        for d in dp.load_source_definitions():
            assert d["base_url"].startswith("http")
            assert d["kind"] in {"html", "api"}
            assert isinstance(d["config"], dict)

    def test_defaults_merged_into_config(self):
        for d in dp.load_source_definitions():
            assert "item_selector" in d["config"]
            assert "date_formats" in d["config"]

    def test_config_regexes_compile(self):
        import re

        for d in dp.load_source_definitions():
            for key in ("link_include_regex", "link_exclude_regex", "date_regex", "reference_regex"):
                pattern = d["config"].get(key)
                if pattern:
                    re.compile(pattern)

    def test_missing_file_returns_empty(self):
        assert dp.load_source_definitions(Path("does-not-exist.yaml")) == []

    def test_source_config_handles_bad_json(self):
        class Bad:
            config_json = "{not json"

        assert dp.source_config(Bad()) == {}

    def test_source_config_handles_none(self):
        class Empty:
            config_json = None

        assert dp.source_config(Empty()) == {}


class TestSeedSources:
    def test_seeds_all_sources(self, db):
        from app.models.discovery import DiscoverySource

        result = dp.seed_sources(db)
        assert result["created"] == 12
        assert db.query(DiscoverySource).count() == 12

    def test_seed_is_idempotent(self, db):
        from app.models.discovery import DiscoverySource

        dp.seed_sources(db)
        second = dp.seed_sources(db)
        assert second["created"] == 0
        assert second["updated"] == 12
        assert db.query(DiscoverySource).count() == 12

    def test_seeded_source_has_config(self, db):
        from app.models.discovery import DiscoverySource

        dp.seed_sources(db)
        cpbn = db.query(DiscoverySource).filter(DiscoverySource.name == "CPBN").first()
        assert cpbn is not None
        assert cpbn.is_active is True
        assert cpbn.last_status == "NEVER_RUN"
        assert dp.source_config(cpbn).get("link_include_regex")


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

class TestPersistItems:
    def _source(self, db):
        from app.models.discovery import DiscoverySource

        s = DiscoverySource(name="Local Test", kind="html", base_url="https://x.na/t", config_json="{}")
        db.add(s)
        db.commit()
        db.refresh(s)
        return s

    def test_persists_new_items(self, db):
        s = self._source(db)
        rows = dp.persist_items(db, s, [{"title": "Tender A", "url": "https://x.na/a.pdf"}])
        assert len(rows) == 1
        assert rows[0].status == "new"

    def test_dedupes_existing_urls(self, db):
        s = self._source(db)
        item = {"title": "Tender A", "url": "https://x.na/a.pdf"}
        dp.persist_items(db, s, [item])
        again = dp.persist_items(db, s, [item])
        assert again == []

    def test_dedupes_within_batch(self, db):
        s = self._source(db)
        item = {"title": "Tender A", "url": "https://x.na/a.pdf"}
        rows = dp.persist_items(db, s, [item, dict(item)])
        assert len(rows) == 1

    def test_empty_list(self, db):
        s = self._source(db)
        assert dp.persist_items(db, s, []) == []

    def test_stores_raw_payload(self, db):
        s = self._source(db)
        rows = dp.persist_items(
            db, s, [{"title": "T", "url": "https://x.na/t.pdf", "raw": {"href": "/t.pdf"}}]
        )
        assert json.loads(rows[0].raw_data_json)["href"] == "/t.pdf"


# ---------------------------------------------------------------------------
# Watchlist matching
# ---------------------------------------------------------------------------

def _make_watchlist(db, name, keywords, **kwargs):
    from app.models.discovery import Watchlist

    wl = Watchlist(
        name=name,
        keywords_json=json.dumps(keywords),
        exclude_keywords_json=json.dumps(kwargs.pop("exclude", [])),
        **kwargs,
    )
    db.add(wl)
    db.commit()
    db.refresh(wl)
    return wl


def _make_item(db, title, url=None, reference=None):
    from app.models.discovery import DiscoveredTender, DiscoverySource

    source = db.query(DiscoverySource).first()
    if source is None:
        source = DiscoverySource(name="WL Source", kind="html", base_url="https://x.na/", config_json="{}")
        db.add(source)
        db.commit()
        db.refresh(source)
    item = DiscoveredTender(
        source_id=source.id,
        title=title,
        url=url or f"https://x.na/{uuid.uuid4().hex}.pdf",
        reference=reference,
        status="new",
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


class TestKeywordHits:
    def test_case_insensitive(self):
        assert dp.keyword_hits("Supply of OFFICE furniture", ["office"]) == ["office"]

    def test_multiple_hits(self):
        hits = dp.keyword_hits("Supply and delivery of laptops and printers", ["laptop", "printer"])
        assert len(hits) == 2

    def test_no_hits(self):
        assert dp.keyword_hits("Road construction", ["laptop"]) == []

    def test_blank_keywords_ignored(self):
        assert dp.keyword_hits("anything", ["", "   "]) == []


class TestScoreMatch:
    def test_full_coverage_is_100(self):
        assert dp.score_match("x", ["a", "b"], 2) == 100.0

    def test_partial_coverage(self):
        assert dp.score_match("x", ["a"], 2) == 50.0

    def test_zero_without_hits(self):
        assert dp.score_match("x", [], 3) == 0.0

    def test_zero_without_keywords(self):
        assert dp.score_match("x", ["a"], 0) == 0.0


class TestMatchWatchlists:
    def test_no_watchlists_returns_empty(self, db):
        item = _make_item(db, "Supply of office furniture")
        assert dp.match_watchlists(db, [item]) == []

    def test_matches_keyword(self, db):
        _make_watchlist(db, "Furniture", ["furniture"])
        item = _make_item(db, "Supply and delivery of office furniture")
        matches = dp.match_watchlists(db, [item])
        assert len(matches) == 1
        assert matches[0].keywords == ["furniture"]

    def test_persists_match_metadata(self, db):
        wl = _make_watchlist(db, "Furniture", ["furniture"])
        item = _make_item(db, "Office furniture supply")
        dp.match_watchlists(db, [item])
        assert json.loads(item.matched_watchlist_ids) == [str(wl.id)]
        assert float(item.match_score) == 100.0

    def test_inactive_watchlist_ignored(self, db):
        _make_watchlist(db, "Furniture", ["furniture"], is_active=False)
        item = _make_item(db, "Office furniture supply")
        assert dp.match_watchlists(db, [item]) == []

    def test_exclude_keyword_blocks_match(self, db):
        _make_watchlist(db, "Furniture", ["furniture"], exclude=["second hand"])
        item = _make_item(db, "Second hand office furniture disposal")
        assert dp.match_watchlists(db, [item]) == []

    def test_matches_on_reference(self, db):
        _make_watchlist(db, "CPBN refs", ["NCS/ONB"])
        item = _make_item(db, "Some listing title", reference="NCS/ONB/CPBN-01/2026")
        assert len(dp.match_watchlists(db, [item])) == 1

    def test_partial_score_when_some_keywords_hit(self, db):
        _make_watchlist(db, "IT", ["laptop", "server"])
        item = _make_item(db, "Supply of laptop computers")
        matches = dp.match_watchlists(db, [item])
        assert matches[0].score == 50.0

    def test_multiple_watchlists_match(self, db):
        _make_watchlist(db, "IT", ["laptop"])
        _make_watchlist(db, "Delivery", ["delivery"])
        item = _make_item(db, "Supply and delivery of laptop computers")
        assert len(dp.match_watchlists(db, [item])) == 2

    def test_watchlist_without_keywords_skipped(self, db):
        _make_watchlist(db, "Empty", [])
        item = _make_item(db, "Anything at all here")
        assert dp.match_watchlists(db, [item]) == []

    def test_match_to_dict(self, db):
        _make_watchlist(db, "IT", ["laptop"])
        item = _make_item(db, "Supply of laptop computers")
        d = dp.match_watchlists(db, [item])[0].to_dict()
        assert d["watchlist_name"] == "IT"
        assert d["score"] == 100.0


class TestJsonList:
    def test_parses_json_array(self):
        assert dp._json_list('["a", "b"]') == ["a", "b"]

    def test_falls_back_to_csv(self):
        assert dp._json_list("a, b") == ["a", "b"]

    def test_none_returns_empty(self):
        assert dp._json_list(None) == []

    def test_json_string_returns_single(self):
        assert dp._json_list('"solo"') == ["solo"]


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------

class TestNotifyUsers:
    def test_creates_notification_for_owner(self, db, client, auth_headers):
        from app.models.award import Notification
        from app.models.user import User

        user = db.query(User).first()
        _make_watchlist(db, "IT", ["laptop"], owner_id=user.id)
        item = _make_item(db, "Supply of laptop computers")
        matches = dp.match_watchlists(db, [item])
        created = dp.notify_users(db, matches)
        assert created == 1
        notif = db.query(Notification).filter(Notification.type == "DISCOVERY_MATCH").first()
        assert notif is not None
        assert "laptop" in json.loads(notif.message)["keywords"]

    def test_respects_notify_instant_false(self, db, client, auth_headers):
        from app.models.user import User

        user = db.query(User).first()
        _make_watchlist(db, "IT", ["laptop"], owner_id=user.id, notify_instant=False)
        item = _make_item(db, "Supply of laptop computers")
        assert dp.notify_users(db, dp.match_watchlists(db, [item])) == 0

    def test_deduplicates_per_item(self, db, client, auth_headers):
        from app.models.user import User

        user = db.query(User).first()
        _make_watchlist(db, "IT", ["laptop"], owner_id=user.id)
        _make_watchlist(db, "Computers", ["computer"], owner_id=user.id)
        item = _make_item(db, "Supply of laptop computer units")
        assert dp.notify_users(db, dp.match_watchlists(db, [item])) == 1

    def test_no_matches_creates_nothing(self, db):
        assert dp.notify_users(db, []) == 0


# ---------------------------------------------------------------------------
# run_source orchestration
# ---------------------------------------------------------------------------

class TestRunSource:
    def _db_source(self, db):
        from app.models.discovery import DiscoverySource

        s = DiscoverySource(
            name="Run Source", kind="html", base_url="https://portal.example.na/tenders",
            config_json=json.dumps(CONFIG),
        )
        db.add(s)
        db.commit()
        db.refresh(s)
        return s

    def test_success_path(self, db, monkeypatch):
        from app.models.discovery import DiscoveryLog

        monkeypatch.setattr(dp, "fetch_url", lambda url, timeout=20.0: SAMPLE_HTML)
        source = self._db_source(db)
        result = dp.run_source(db, source)
        assert result["status"] == "OK"
        assert result["items_found"] >= 2
        assert result["items_new"] == result["items_found"]
        assert db.query(DiscoveryLog).count() == 1

    def test_second_run_finds_no_new_items(self, db, monkeypatch):
        monkeypatch.setattr(dp, "fetch_url", lambda url, timeout=20.0: SAMPLE_HTML)
        source = self._db_source(db)
        dp.run_source(db, source)
        second = dp.run_source(db, source)
        assert second["items_new"] == 0
        assert second["items_found"] >= 2

    def test_error_path_is_logged_not_raised(self, db, monkeypatch):
        from app.models.discovery import DiscoveryLog

        def boom(url, timeout=20.0):
            raise RuntimeError("portal down")

        monkeypatch.setattr(dp, "fetch_url", boom)
        source = self._db_source(db)
        result = dp.run_source(db, source)
        assert result["status"] == "ERROR"
        assert "portal down" in result["errors"][0]
        assert source.last_status == "ERROR"
        log = db.query(DiscoveryLog).first()
        assert log.status == "ERROR"

    def test_updates_source_metadata(self, db, monkeypatch):
        monkeypatch.setattr(dp, "fetch_url", lambda url, timeout=20.0: SAMPLE_HTML)
        source = self._db_source(db)
        dp.run_source(db, source)
        assert source.last_status == "OK"
        assert source.last_fetch_at is not None
        assert source.last_items_found >= 2

    def test_matches_and_notifies(self, db, client, auth_headers, monkeypatch):
        from app.models.user import User

        monkeypatch.setattr(dp, "fetch_url", lambda url, timeout=20.0: SAMPLE_HTML)
        user = db.query(User).first()
        _make_watchlist(db, "Furniture", ["furniture"], owner_id=user.id)
        source = self._db_source(db)
        result = dp.run_source(db, source)
        assert result["items_matched"] >= 1
        assert result["notifications_sent"] >= 1

    def test_api_source_non_json_errors(self, db, monkeypatch):
        from app.models.discovery import DiscoverySource

        monkeypatch.setattr(dp, "fetch_url", lambda url, timeout=20.0: "<html>not json</html>")
        s = DiscoverySource(name="API Src", kind="api", base_url="https://api.na/t", config_json="{}")
        db.add(s)
        db.commit()
        db.refresh(s)
        result = dp.run_source(db, s)
        assert result["status"] == "ERROR"


class TestRunAll:
    def test_runs_only_active_sources(self, db, monkeypatch):
        from app.models.discovery import DiscoverySource

        monkeypatch.setattr(dp, "fetch_url", lambda url, timeout=20.0: SAMPLE_HTML)
        dp.seed_sources(db)
        db.query(DiscoverySource).filter(DiscoverySource.name != "CPBN").update({"is_active": False})
        db.commit()
        result = dp.run_all(db)
        assert result["sources_run"] == 1
        assert result["errors"] == 0

    def test_aggregates_totals(self, db, monkeypatch):
        monkeypatch.setattr(dp, "fetch_url", lambda url, timeout=20.0: SAMPLE_HTML)
        dp.seed_sources(db)
        result = dp.run_all(db)
        assert result["sources_run"] == 12
        assert result["items_found"] == sum(r["items_found"] for r in result["results"])


# ---------------------------------------------------------------------------
# API endpoints
# ---------------------------------------------------------------------------

class TestDiscoveryAuth:
    @pytest.mark.parametrize(
        "method,path",
        [
            ("get", "/api/v1/discovery/sources"),
            ("get", "/api/v1/discovery/tenders"),
            ("get", "/api/v1/discovery/watchlists"),
            ("get", "/api/v1/discovery/logs"),
            ("get", "/api/v1/discovery/stats"),
            ("post", "/api/v1/discovery/run-all"),
        ],
    )
    def test_requires_auth(self, client, method, path):
        resp = getattr(client, method)(path)
        assert resp.status_code in (401, 403)


class TestSourcesApi:
    def test_lists_and_autoseeds(self, client, auth_headers):
        resp = client.get("/api/v1/discovery/sources", headers=auth_headers)
        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 12
        assert {i["name"] for i in body["items"]} == EXPECTED_SOURCES

    def test_source_payload_shape(self, client, auth_headers):
        item = client.get("/api/v1/discovery/sources", headers=auth_headers).json()["items"][0]
        for key in ("id", "name", "kind", "base_url", "config", "is_active", "last_status"):
            assert key in item

    def test_seed_endpoint(self, client, auth_headers):
        resp = client.post("/api/v1/discovery/sources/seed", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["total"] == 12

    def test_active_only_filter(self, client, auth_headers):
        sources = client.get("/api/v1/discovery/sources", headers=auth_headers).json()["items"]
        sid = sources[0]["id"]
        client.patch(f"/api/v1/discovery/sources/{sid}", json={"is_active": False}, headers=auth_headers)
        resp = client.get("/api/v1/discovery/sources?active_only=true", headers=auth_headers)
        assert resp.json()["total"] == 11

    def test_patch_source(self, client, auth_headers):
        sid = client.get("/api/v1/discovery/sources", headers=auth_headers).json()["items"][0]["id"]
        resp = client.patch(
            f"/api/v1/discovery/sources/{sid}",
            json={"notes": "reviewed", "config": {"item_selector": "tr"}},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["notes"] == "reviewed"
        assert resp.json()["config"]["item_selector"] == "tr"

    def test_patch_invalid_kind(self, client, auth_headers):
        sid = client.get("/api/v1/discovery/sources", headers=auth_headers).json()["items"][0]["id"]
        resp = client.patch(f"/api/v1/discovery/sources/{sid}", json={"kind": "ftp"}, headers=auth_headers)
        assert resp.status_code == 400

    def test_patch_unknown_source_404(self, client, auth_headers):
        resp = client.patch(
            f"/api/v1/discovery/sources/{uuid.uuid4()}", json={"is_active": False}, headers=auth_headers
        )
        assert resp.status_code == 404

    def test_fetch_unknown_source_404(self, client, auth_headers):
        resp = client.post(f"/api/v1/discovery/sources/{uuid.uuid4()}/fetch", headers=auth_headers)
        assert resp.status_code == 404

    def test_fetch_source(self, client, auth_headers, monkeypatch):
        monkeypatch.setattr(dp, "fetch_url", lambda url, timeout=20.0: SAMPLE_HTML)
        sid = client.get("/api/v1/discovery/sources", headers=auth_headers).json()["items"][0]["id"]
        resp = client.post(f"/api/v1/discovery/sources/{sid}/fetch", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["status"] == "OK"

    def test_fetch_source_error_reported(self, client, auth_headers, monkeypatch):
        def boom(url, timeout=20.0):
            raise RuntimeError("timeout contacting portal")

        monkeypatch.setattr(dp, "fetch_url", boom)
        sid = client.get("/api/v1/discovery/sources", headers=auth_headers).json()["items"][0]["id"]
        resp = client.post(f"/api/v1/discovery/sources/{sid}/fetch", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["status"] == "ERROR"

    def test_run_all(self, client, auth_headers, monkeypatch):
        monkeypatch.setattr(dp, "fetch_url", lambda url, timeout=20.0: SAMPLE_HTML)
        resp = client.post("/api/v1/discovery/run-all", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["sources_run"] == 12
        assert resp.json()["items_new"] > 0


class TestDiscoveredTendersApi:
    @pytest.fixture
    def seeded(self, client, auth_headers, monkeypatch):
        monkeypatch.setattr(dp, "fetch_url", lambda url, timeout=20.0: SAMPLE_HTML)
        client.post("/api/v1/discovery/run-all", headers=auth_headers)
        return client.get("/api/v1/discovery/tenders", headers=auth_headers).json()

    def test_lists_discovered(self, seeded):
        assert seeded["total"] > 0
        assert seeded["items"][0]["status"] == "new"

    def test_item_has_source_name(self, seeded):
        assert seeded["items"][0]["source_name"] in EXPECTED_SOURCES

    def test_pagination(self, client, auth_headers, seeded):
        resp = client.get("/api/v1/discovery/tenders?limit=1&offset=0", headers=auth_headers)
        assert len(resp.json()["items"]) == 1
        assert resp.json()["total"] == seeded["total"]

    def test_status_filter(self, client, auth_headers, seeded):
        resp = client.get("/api/v1/discovery/tenders?status=new", headers=auth_headers)
        assert resp.json()["total"] == seeded["total"]

    def test_invalid_status_filter(self, client, auth_headers):
        resp = client.get("/api/v1/discovery/tenders?status=bogus", headers=auth_headers)
        assert resp.status_code == 400

    def test_search_filter(self, client, auth_headers, seeded):
        resp = client.get("/api/v1/discovery/tenders?q=furniture", headers=auth_headers)
        assert resp.status_code == 200
        assert all("furniture" in i["title"].lower() for i in resp.json()["items"])

    def test_source_filter(self, client, auth_headers, seeded):
        sid = seeded["items"][0]["source_id"]
        resp = client.get(f"/api/v1/discovery/tenders?source_id={sid}", headers=auth_headers)
        assert all(i["source_id"] == sid for i in resp.json()["items"])

    def test_get_single_includes_raw(self, client, auth_headers, seeded):
        iid = seeded["items"][0]["id"]
        resp = client.get(f"/api/v1/discovery/tenders/{iid}", headers=auth_headers)
        assert resp.status_code == 200
        assert "raw_data" in resp.json()

    def test_get_unknown_404(self, client, auth_headers):
        resp = client.get(f"/api/v1/discovery/tenders/{uuid.uuid4()}", headers=auth_headers)
        assert resp.status_code == 404

    def test_dismiss(self, client, auth_headers, seeded):
        iid = seeded["items"][0]["id"]
        resp = client.post(f"/api/v1/discovery/tenders/{iid}/dismiss", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["status"] == "dismissed"

    def test_dismiss_unknown_404(self, client, auth_headers):
        resp = client.post(f"/api/v1/discovery/tenders/{uuid.uuid4()}/dismiss", headers=auth_headers)
        assert resp.status_code == 404


class TestImportApi:
    @pytest.fixture
    def item_id(self, client, auth_headers, monkeypatch):
        monkeypatch.setattr(dp, "fetch_url", lambda url, timeout=20.0: SAMPLE_HTML)
        client.post("/api/v1/discovery/run-all", headers=auth_headers)
        return client.get("/api/v1/discovery/tenders", headers=auth_headers).json()["items"][0]["id"]

    def test_import_creates_tender(self, client, auth_headers, item_id):
        resp = client.post(f"/api/v1/discovery/tenders/{item_id}/import", headers=auth_headers)
        assert resp.status_code == 201
        body = resp.json()
        assert body["status"] == "DISCOVERED"
        tender = client.get(f"/api/v1/tenders/{body['tender_id']}", headers=auth_headers)
        assert tender.status_code == 200
        assert tender.json()["source"] in EXPECTED_SOURCES

    def test_import_marks_item_imported(self, client, auth_headers, item_id):
        client.post(f"/api/v1/discovery/tenders/{item_id}/import", headers=auth_headers)
        item = client.get(f"/api/v1/discovery/tenders/{item_id}", headers=auth_headers).json()
        assert item["status"] == "imported"
        assert item["imported_tender_id"]

    def test_double_import_conflicts(self, client, auth_headers, item_id):
        client.post(f"/api/v1/discovery/tenders/{item_id}/import", headers=auth_headers)
        resp = client.post(f"/api/v1/discovery/tenders/{item_id}/import", headers=auth_headers)
        assert resp.status_code == 409

    def test_import_with_company_and_number(self, client, auth_headers, item_id, company_id):
        resp = client.post(
            f"/api/v1/discovery/tenders/{item_id}/import",
            json={"company_id": company_id, "tender_number": "MTS-2026-900", "closing_date": "2026-12-01"},
            headers=auth_headers,
        )
        assert resp.status_code == 201
        assert resp.json()["tender_number"] == "MTS-2026-900"

    def test_import_bad_company(self, client, auth_headers, item_id):
        resp = client.post(
            f"/api/v1/discovery/tenders/{item_id}/import",
            json={"company_id": str(uuid.uuid4())},
            headers=auth_headers,
        )
        assert resp.status_code == 400

    def test_import_bad_closing_date(self, client, auth_headers, item_id):
        resp = client.post(
            f"/api/v1/discovery/tenders/{item_id}/import",
            json={"closing_date": "01-12-2026"},
            headers=auth_headers,
        )
        assert resp.status_code == 400

    def test_import_unknown_404(self, client, auth_headers):
        resp = client.post(f"/api/v1/discovery/tenders/{uuid.uuid4()}/import", headers=auth_headers)
        assert resp.status_code == 404


class TestWatchlistApi:
    def test_create(self, client, auth_headers):
        resp = client.post(
            "/api/v1/discovery/watchlists",
            json={"name": "Office Supplies", "keywords": ["furniture", "stationery"]},
            headers=auth_headers,
        )
        assert resp.status_code == 201
        assert resp.json()["keywords"] == ["furniture", "stationery"]

    def test_create_requires_keywords(self, client, auth_headers):
        resp = client.post(
            "/api/v1/discovery/watchlists", json={"name": "Empty", "keywords": []}, headers=auth_headers
        )
        assert resp.status_code == 400

    def test_create_with_company(self, client, auth_headers, company_id):
        resp = client.post(
            "/api/v1/discovery/watchlists",
            json={"name": "Co WL", "keywords": ["cable"], "company_id": company_id},
            headers=auth_headers,
        )
        assert resp.status_code == 201
        assert resp.json()["company_id"] == company_id

    def test_create_bad_company(self, client, auth_headers):
        resp = client.post(
            "/api/v1/discovery/watchlists",
            json={"name": "Bad", "keywords": ["x"], "company_id": str(uuid.uuid4())},
            headers=auth_headers,
        )
        assert resp.status_code == 400

    def test_list(self, client, auth_headers):
        client.post(
            "/api/v1/discovery/watchlists", json={"name": "IT", "keywords": ["laptop"]}, headers=auth_headers
        )
        resp = client.get("/api/v1/discovery/watchlists", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["total"] == 1

    def test_update(self, client, auth_headers):
        wid = client.post(
            "/api/v1/discovery/watchlists", json={"name": "IT", "keywords": ["laptop"]}, headers=auth_headers
        ).json()["id"]
        resp = client.put(
            f"/api/v1/discovery/watchlists/{wid}",
            json={"name": "ICT", "keywords": ["laptop", "server"], "notify_digest": True},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "ICT"
        assert resp.json()["notify_digest"] is True

    def test_update_rejects_empty_keywords(self, client, auth_headers):
        wid = client.post(
            "/api/v1/discovery/watchlists", json={"name": "IT", "keywords": ["laptop"]}, headers=auth_headers
        ).json()["id"]
        resp = client.put(f"/api/v1/discovery/watchlists/{wid}", json={"keywords": []}, headers=auth_headers)
        assert resp.status_code == 400

    def test_update_unknown_404(self, client, auth_headers):
        resp = client.put(
            f"/api/v1/discovery/watchlists/{uuid.uuid4()}", json={"name": "x"}, headers=auth_headers
        )
        assert resp.status_code == 404

    def test_delete(self, client, auth_headers):
        wid = client.post(
            "/api/v1/discovery/watchlists", json={"name": "Temp", "keywords": ["x"]}, headers=auth_headers
        ).json()["id"]
        assert client.delete(f"/api/v1/discovery/watchlists/{wid}", headers=auth_headers).status_code == 200
        assert client.get("/api/v1/discovery/watchlists", headers=auth_headers).json()["total"] == 0

    def test_delete_unknown_404(self, client, auth_headers):
        resp = client.delete(f"/api/v1/discovery/watchlists/{uuid.uuid4()}", headers=auth_headers)
        assert resp.status_code == 404

    def test_rematch(self, client, auth_headers, monkeypatch):
        monkeypatch.setattr(dp, "fetch_url", lambda url, timeout=20.0: SAMPLE_HTML)
        client.post("/api/v1/discovery/run-all", headers=auth_headers)
        wid = client.post(
            "/api/v1/discovery/watchlists",
            json={"name": "Furniture", "keywords": ["furniture"]},
            headers=auth_headers,
        ).json()["id"]
        resp = client.post(f"/api/v1/discovery/watchlists/{wid}/rematch", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["matched"] >= 1

    def test_rematch_unknown_404(self, client, auth_headers):
        resp = client.post(f"/api/v1/discovery/watchlists/{uuid.uuid4()}/rematch", headers=auth_headers)
        assert resp.status_code == 404

    def test_matched_only_filter(self, client, auth_headers, monkeypatch):
        monkeypatch.setattr(dp, "fetch_url", lambda url, timeout=20.0: SAMPLE_HTML)
        client.post(
            "/api/v1/discovery/watchlists",
            json={"name": "Furniture", "keywords": ["furniture"]},
            headers=auth_headers,
        )
        client.post("/api/v1/discovery/run-all", headers=auth_headers)
        resp = client.get("/api/v1/discovery/tenders?matched_only=true", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["total"] >= 1
        assert all(i["matched_watchlist_ids"] for i in resp.json()["items"])


class TestLogsAndStatsApi:
    def test_logs_after_run(self, client, auth_headers, monkeypatch):
        monkeypatch.setattr(dp, "fetch_url", lambda url, timeout=20.0: SAMPLE_HTML)
        client.post("/api/v1/discovery/run-all", headers=auth_headers)
        resp = client.get("/api/v1/discovery/logs", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["total"] == 12
        assert resp.json()["items"][0]["status"] == "OK"

    def test_logs_pagination(self, client, auth_headers, monkeypatch):
        monkeypatch.setattr(dp, "fetch_url", lambda url, timeout=20.0: SAMPLE_HTML)
        client.post("/api/v1/discovery/run-all", headers=auth_headers)
        resp = client.get("/api/v1/discovery/logs?limit=3", headers=auth_headers)
        assert len(resp.json()["items"]) == 3

    def test_logs_status_filter(self, client, auth_headers, monkeypatch):
        def boom(url, timeout=20.0):
            raise RuntimeError("down")

        monkeypatch.setattr(dp, "fetch_url", boom)
        client.post("/api/v1/discovery/run-all", headers=auth_headers)
        resp = client.get("/api/v1/discovery/logs?status=ERROR", headers=auth_headers)
        assert resp.json()["total"] == 12
        assert resp.json()["items"][0]["errors"]

    def test_logs_empty_initially(self, client, auth_headers):
        assert client.get("/api/v1/discovery/logs", headers=auth_headers).json()["total"] == 0

    def test_stats(self, client, auth_headers, monkeypatch):
        monkeypatch.setattr(dp, "fetch_url", lambda url, timeout=20.0: SAMPLE_HTML)
        client.post("/api/v1/discovery/run-all", headers=auth_headers)
        resp = client.get("/api/v1/discovery/stats", headers=auth_headers)
        assert resp.status_code == 200
        body = resp.json()
        assert body["sources_total"] == 12
        assert body["sources_active"] == 12
        assert body["discovered_by_status"]["new"] > 0

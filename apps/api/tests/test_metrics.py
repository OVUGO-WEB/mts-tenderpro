"""
Tests for Observability / Metrics (§55)

Covers:
  - Counter/Gauge/Histogram data structures
  - Prometheus output format
  - JSON metrics endpoint
  - Detailed health endpoint
  - Timed context manager
  - Integration with OCR tracking
"""
from __future__ import annotations

import uuid
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient


# ---------------------------------------------------------------------------
# Metric primitives tests
# ---------------------------------------------------------------------------

class TestCounter:
    def test_increment(self):
        from app.services.metrics import _Counter
        c = _Counter("test_counter", "A test counter")
        c.inc()
        c.inc()
        assert c.get() == 2

    def test_increment_with_labels(self):
        from app.services.metrics import _Counter
        c = _Counter("test", "desc", ["status"])
        c.inc({"status": "success"})
        c.inc({"status": "success"})
        c.inc({"status": "failed"})
        assert c.get({"status": "success"}) == 2
        assert c.get({"status": "failed"}) == 1

    def test_prom_output(self):
        from app.services.metrics import _Counter
        c = _Counter("test_total", "Test counter")
        c.inc()
        lines = c.to_prom_lines()
        assert "# HELP test_total Test counter" in lines
        assert "# TYPE test_total counter" in lines
        assert "test_total 1.0" in lines


class TestGauge:
    def test_set_and_get(self):
        from app.services.metrics import _Gauge
        g = _Gauge("test_gauge", "A gauge")
        g.set(42.0)
        assert g.get() == 42.0

    def test_inc_dec(self):
        from app.services.metrics import _Gauge
        g = _Gauge("test", "desc")
        g.inc(amount=5)
        g.dec(amount=2)
        assert g.get() == 3

    def test_prom_output(self):
        from app.services.metrics import _Gauge
        g = _Gauge("test_gauge", "Test gauge")
        g.set(99.5)
        lines = g.to_prom_lines()
        assert "# HELP test_gauge Test gauge" in lines
        assert "# TYPE test_gauge gauge" in lines
        assert "test_gauge 99.5" in lines


class TestHistogram:
    def test_observe(self):
        from app.services.metrics import _Histogram
        h = _Histogram("test_hist", "A histogram")
        h.observe(0.5)
        h.observe(1.0)
        h.observe(1.5)
        lines = h.to_prom_lines()
        assert "# TYPE test_hist histogram" in lines
        assert any("test_hist_count" in l and "3" in l for l in lines)


# ---------------------------------------------------------------------------
# Metrics collector tests
# ---------------------------------------------------------------------------

class TestMetricsCollector:
    def test_prometheus_output_not_empty(self):
        from app.services.metrics import MetricsCollector
        m = MetricsCollector()
        output = m.get_prometheus_metrics()
        assert len(output) > 0
        assert "tenderpro_ocr_documents_total" in output
        assert "tenderpro_ai_latency_seconds" in output

    def test_json_metrics_structure(self):
        from app.services.metrics import MetricsCollector
        m = MetricsCollector()
        data = m.get_json_metrics()
        assert "ocr" in data
        assert "ai" in data
        assert "queue" in data
        assert "system" not in data  # system is added by endpoint

    def test_ocr_tracking(self):
        from app.services.metrics import MetricsCollector
        m = MetricsCollector()
        m.ocr_documents_total.inc({"status": "success"})
        m.ocr_confidence_avg.set(0.95)
        data = m.get_json_metrics()
        assert data["ocr"]["documents_total"]["success"] == 1.0
        assert data["ocr"]["avg_confidence"] == 0.95

    def test_ai_tracking(self):
        from app.services.metrics import MetricsCollector
        m = MetricsCollector()
        m.ai_evaluations_total.inc({"type": "bid_decision"})
        m.ai_latency.observe(0.5)
        data = m.get_json_metrics()
        assert data["ai"]["evaluations_total"]["bid_decision"] == 1.0

    def test_tender_count(self):
        from app.services.metrics import MetricsCollector
        m = MetricsCollector()
        m.tenders_total.set(5)
        data = m.get_json_metrics()
        assert data["tenders"]["total"] == 5.0


# ---------------------------------------------------------------------------
# Timed context manager tests
# ---------------------------------------------------------------------------

class TestTimed:
    def test_records_latency(self):
        from app.services.metrics import timed, metrics
        # Count before
        before_count = len(metrics.ai_latency._observations)
        before_evals = metrics.ai_evaluations_total.get({"type": "bid_decision"})

        with timed("bid_decision"):
            pass  # instant

        assert len(metrics.ai_latency._observations) == before_count + 1
        assert metrics.ai_evaluations_total.get({"type": "bid_decision"}) == before_evals + 1

    def test_handles_exception(self):
        from app.services.metrics import timed, metrics
        before_count = len(metrics.ai_latency._observations)

        try:
            with timed("risk"):
                raise ValueError("test")
        except ValueError:
            pass

        # Should still record the timing
        assert len(metrics.ai_latency._observations) == before_count + 1


# ---------------------------------------------------------------------------
# Singleton test
# ---------------------------------------------------------------------------

class TestSingleton:
    def test_metrics_exported(self):
        from app.services.metrics import metrics
        assert metrics is not None
        assert hasattr(metrics, "ocr_documents_total")
        assert hasattr(metrics, "get_prometheus_metrics")
        assert hasattr(metrics, "get_json_metrics")


# ---------------------------------------------------------------------------
# API integration tests
# ---------------------------------------------------------------------------

class TestMetricsAPI:
    def test_prometheus_endpoint_no_auth(self, client):
        resp = client.get("/api/v1/metrics")
        assert resp.status_code == 200
        assert "text/plain" in resp.headers["content-type"]
        assert "tenderpro_ocr_documents_total" in resp.text

    def test_prometheus_output_format(self, client):
        resp = client.get("/api/v1/metrics")
        lines = resp.text.strip().split("\n")
        # Should have HELP, TYPE, and value lines
        has_help = any(l.startswith("# HELP") for l in lines)
        has_type = any(l.startswith("# TYPE") for l in lines)
        assert has_help
        assert has_type

    def test_json_metrics_requires_auth(self, client):
        resp = client.get("/api/v1/metrics/json")
        assert resp.status_code == 401

    def test_json_metrics_returns_data(self, client, auth_headers, tender_id):
        resp = client.get("/api/v1/metrics/json", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "metrics" in data
        assert "system" in data

    def test_detailed_health_no_auth(self, client):
        resp = client.get("/api/v1/health/detailed")
        assert resp.status_code == 200
        data = resp.json()
        assert "status" in data
        assert "metrics" in data

    def test_detailed_health_has_metrics(self, client):
        resp = client.get("/api/v1/health/detailed")
        data = resp.json()
        assert "ocr_success_rate" in data["metrics"]
        assert "ai_evaluations" in data["metrics"]

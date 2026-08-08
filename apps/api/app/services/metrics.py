"""
Observability Service (§55)

Tracks platform metrics:
  - OCR success rate (documents processed vs failed)
  - AI latency (bid decision, company match, risk evaluation timing)
  - Queue length (pending OCR jobs)
  - Request counts and error rates

Provides /metrics endpoint in Prometheus-compatible format.
"""
from __future__ import annotations

import time
import threading
from dataclasses import dataclass, field
from typing import Any, Optional


# ---------------------------------------------------------------------------
# Metric counters (thread-safe in-memory)
# ---------------------------------------------------------------------------

class _Counter:
    def __init__(self, name: str, description: str, labels: list[str] | None = None):
        self.name = name
        self.description = description
        self.labels = labels or []
        self._values: dict[str, float] = {}
        self._lock = threading.Lock()

    def inc(self, labels: dict[str, str] | None = None, amount: float = 1.0):
        key = self._label_key(labels or {})
        with self._lock:
            self._values[key] = self._values.get(key, 0) + amount

    def get(self, labels: dict[str, str] | None = None) -> float:
        key = self._label_key(labels or {})
        with self._lock:
            return self._values.get(key, 0)

    def _label_key(self, labels: dict[str, str]) -> str:
        if not labels:
            return ""
        return ",".join(f'{k}="{v}"' for k, v in sorted(labels.items()))

    def to_prom_lines(self) -> list[str]:
        lines = [f"# HELP {self.name} {self.description}", f"# TYPE {self.name} counter"]
        with self._lock:
            for key, value in sorted(self._values.items()):
                if key:
                    lines.append(f'{self.name}{{{key}}} {value}')
                else:
                    lines.append(f'{self.name} {value}')
        return lines


class _Gauge:
    def __init__(self, name: str, description: str, labels: list[str] | None = None):
        self.name = name
        self.description = description
        self.labels = labels or []
        self._values: dict[str, float] = {}
        self._lock = threading.Lock()

    def set(self, value: float, labels: dict[str, str] | None = None):
        key = self._label_key(labels or {})
        with self._lock:
            self._values[key] = value

    def inc(self, labels: dict[str, str] | None = None, amount: float = 1.0):
        key = self._label_key(labels or {})
        with self._lock:
            self._values[key] = self._values.get(key, 0) + amount

    def dec(self, labels: dict[str, str] | None = None, amount: float = 1.0):
        key = self._label_key(labels or {})
        with self._lock:
            self._values[key] = max(0, self._values.get(key, 0) - amount)

    def get(self, labels: dict[str, str] | None = None) -> float:
        key = self._label_key(labels or {})
        with self._lock:
            return self._values.get(key, 0)

    def _label_key(self, labels: dict[str, str]) -> str:
        if not labels:
            return ""
        return ",".join(f'{k}="{v}"' for k, v in sorted(labels.items()))

    def to_prom_lines(self) -> list[str]:
        lines = [f"# HELP {self.name} {self.description}", f"# TYPE {self.name} gauge"]
        with self._lock:
            for key, value in sorted(self._values.items()):
                if key:
                    lines.append(f'{self.name}{{{key}}} {value}')
                else:
                    lines.append(f'{self.name} {value}')
        return lines


class _Histogram:
    def __init__(self, name: str, description: str, buckets: list[float] | None = None):
        self.name = name
        self.description = description
        self.buckets = buckets or [0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0]
        self._observations: list[float] = []
        self._lock = threading.Lock()

    def observe(self, value: float):
        with self._lock:
            self._observations.append(value)

    def to_prom_lines(self) -> list[str]:
        lines = [f"# HELP {self.name} {self.description}", f"# TYPE {self.name} histogram"]
        with self._lock:
            sorted_obs = sorted(self._observations)
            count = len(sorted_obs)
            total = sum(sorted_obs)

            for bucket in self.buckets:
                bucket_count = sum(1 for v in sorted_obs if v <= bucket)
                lines.append(f'{self.name}_bucket{{le="{bucket}"}} {bucket_count}')
            lines.append(f'{self.name}_bucket{{le="+Inf"}} {count}')
            lines.append(f'{self.name}_sum {total}')
            lines.append(f'{self.name}_count {count}')
        return lines


# ---------------------------------------------------------------------------
# Metrics registry (singleton)
# ---------------------------------------------------------------------------

class MetricsCollector:
    """Thread-safe in-memory metrics collector.

    Usage:
        metrics = MetricsCollector()
        metrics.occr_success.inc()
        metrics.ai_latency.observe(0.5)
        metrics.queue_length.set(3)
    """

    def __init__(self):
        # OCR metrics
        self.ocr_documents_total = _Counter(
            "tenderpro_ocr_documents_total", "Total OCR documents processed", ["status"]
        )
        self.ocr_success_rate = _Gauge(
            "tenderpro_ocr_success_rate", "OCR success rate (0-1)"
        )
        self.ocr_confidence_avg = _Gauge(
            "tenderpro_ocr_confidence_avg", "Average OCR confidence"
        )

        # AI latency metrics
        self.ai_latency = _Histogram(
            "tenderpro_ai_latency_seconds", "AI evaluation latency in seconds"
        )
        self.ai_evaluations_total = _Counter(
            "tenderpro_ai_evaluations_total", "Total AI evaluations", ["type"]
        )

        # Queue metrics
        self.queue_length = _Gauge(
            "tenderpro_queue_length", "Current queue length", ["queue_type"]
        )

        # Request metrics
        self.http_requests_total = _Counter(
            "tenderpro_http_requests_total", "Total HTTP requests", ["method", "endpoint", "status"]
        )
        self.http_request_duration = _Histogram(
            "tenderpro_http_request_duration_seconds", "HTTP request duration in seconds"
        )

        # Error metrics
        self.errors_total = _Counter(
            "tenderpro_errors_total", "Total errors", ["type"]
        )

        # Business metrics
        self.tenders_total = _Gauge(
            "tenderpro_tenders_total", "Total active tenders"
        )
        self.bids_submitted = _Counter(
            "tenderpro_bids_submitted_total", "Total bids submitted"
        )

    def get_prometheus_metrics(self) -> str:
        """Generate Prometheus-compatible metrics output."""
        lines = []

        for metric in [
            self.ocr_documents_total,
            self.ocr_success_rate,
            self.ocr_confidence_avg,
            self.ai_latency,
            self.ai_evaluations_total,
            self.queue_length,
            self.http_requests_total,
            self.http_request_duration,
            self.errors_total,
            self.tenders_total,
            self.bids_submitted,
        ]:
            lines.extend(metric.to_prom_lines())
            lines.append("")

        return "\n".join(lines)

    def get_json_metrics(self) -> dict[str, Any]:
        """Get metrics as JSON for API consumption."""
        return {
            "ocr": {
                "documents_total": {
                    "success": self.ocr_documents_total.get({"status": "success"}),
                    "failed": self.ocr_documents_total.get({"status": "failed"}),
                },
                "success_rate": self.ocr_success_rate.get(),
                "avg_confidence": self.ocr_confidence_avg.get(),
            },
            "ai": {
                "evaluations_total": {
                    "bid_decision": self.ai_evaluations_total.get({"type": "bid_decision"}),
                    "company_match": self.ai_evaluations_total.get({"type": "company_match"}),
                    "risk": self.ai_evaluations_total.get({"type": "risk"}),
                },
            },
            "queue": {
                "ocr_pending": self.queue_length.get({"queue_type": "ocr"}),
            },
            "requests": {
                "total": sum(
                    v for v in [
                        self.http_requests_total.get(),
                    ]
                ),
            },
            "tenders": {
                "total": self.tenders_total.get(),
            },
        }


# Singleton
metrics = MetricsCollector()


# ---------------------------------------------------------------------------
# Timing helper (context manager)
# ---------------------------------------------------------------------------

class timed:
    """Context manager to time an operation and record latency.

    Usage:
        with timed("bid_decision"):
            result = evaluate_bid_decision(db, tender)
    """

    def __init__(self, metric_name: str, labels: dict[str, str] | None = None):
        self.metric_name = metric_name
        self.labels = labels or {}
        self.start_time: float = 0

    def __enter__(self):
        self.start_time = time.time()
        return self

    def __exit__(self, *args):
        elapsed = time.time() - self.start_time
        if self.metric_name in ("bid_decision", "company_match", "risk"):
            metrics.ai_latency.observe(elapsed)
            metrics.ai_evaluations_total.inc({"type": self.metric_name})
        return False

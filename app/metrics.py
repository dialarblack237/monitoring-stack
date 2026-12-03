"""Prometheus metric definitions for the demo service.

All metrics live on a per-application ``CollectorRegistry`` (not the global default) so
tests can build isolated apps and the exposition contains only what is declared here.
"""
from __future__ import annotations

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram

# Latency buckets (seconds). 0.5 and 1.0 are bucket boundaries on purpose: the
# HighLatencyP95 alert threshold (0.5s) and the SLO latency target sit on them, so
# histogram_quantile() interpolation is exact at those thresholds.
LATENCY_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)


class Metrics:
    """Holds every metric object used by the app."""

    def __init__(self, registry: CollectorRegistry | None = None, version: str = "dev") -> None:
        self.registry = registry or CollectorRegistry()
        self.requests_total = Counter(
            "http_requests_total",
            "Total HTTP requests handled, by method, route template and status code.",
            ["method", "route", "status"],
            registry=self.registry,
        )
        self.request_duration = Histogram(
            "http_request_duration_seconds",
            "HTTP request latency in seconds, by method and route template.",
            ["method", "route"],
            buckets=LATENCY_BUCKETS,
            registry=self.registry,
        )
        self.in_progress = Gauge(
            "http_requests_in_progress",
            "Number of HTTP requests currently being processed.",
            registry=self.registry,
        )
        self.orders_total = Counter(
            "demo_orders_created_total",
            "Business metric: orders successfully created, by product.",
            ["product"],
            registry=self.registry,
        )
        self.chaos_enabled = Gauge(
            "demo_chaos_enabled",
            "1 if the chaos endpoint is enabled for this process (CHAOS_ENABLED=true), else 0.",
            registry=self.registry,
        )
        self.chaos_error_rate = Gauge(
            "demo_chaos_error_rate",
            "Currently injected error probability (0..1).",
            registry=self.registry,
        )
        self.chaos_latency_ms = Gauge(
            "demo_chaos_latency_milliseconds",
            "Currently injected extra latency in milliseconds.",
            registry=self.registry,
        )
        self.build_info = Gauge(
            "demo_build_info",
            "Build information; value is always 1.",
            ["version"],
            registry=self.registry,
        )
        self.build_info.labels(version=version).set(1)

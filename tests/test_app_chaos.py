"""Chaos endpoint: guarded and off by default; injection actually works."""
from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient
from prometheus_client import CollectorRegistry

from app.main import create_app, env_flag
from tests.test_app_metrics import sample


def test_chaos_disabled_by_default_from_env(monkeypatch):
    monkeypatch.delenv("CHAOS_ENABLED", raising=False)
    c = TestClient(create_app(registry=CollectorRegistry()))
    assert c.get("/chaos", params={"error_rate": 1}).status_code == 403
    assert c.get("/").json()["chaos_enabled"] is False


def test_chaos_enabled_through_env(monkeypatch):
    monkeypatch.setenv("CHAOS_ENABLED", "true")
    c = TestClient(create_app(registry=CollectorRegistry()))
    assert c.get("/chaos", params={"error_rate": 0.5}).status_code == 200


@pytest.mark.parametrize("value,expected", [("1", True), ("TRUE", True), ("yes", True), ("0", False),
                                            ("false", False), ("", False), ("nonsense", False)])
def test_env_flag_parsing(monkeypatch, value, expected):
    monkeypatch.setenv("X_FLAG", value)
    assert env_flag("X_FLAG") is expected


def test_disabled_chaos_rejects_post_and_delete(client):
    assert client.post("/chaos", params={"error_rate": 1}).status_code == 403
    assert client.delete("/chaos").status_code == 403


def test_disabled_chaos_never_alters_traffic(client):
    client.get("/chaos", params={"error_rate": 1, "latency_ms": 500})
    assert all(client.get("/api/items").status_code == 200 for _ in range(10))


def test_error_injection_full_rate(chaos_client):
    chaos_client.get("/chaos", params={"error_rate": 1.0})
    assert all(chaos_client.get("/api/items").status_code == 500 for _ in range(5))
    assert sample(chaos_client, "http_requests_total", route="/api/items", status="500") == 5.0


def test_error_injection_partial_rate_is_probabilistic(chaos_client):
    chaos_client.app.state.chaos.rng.seed(1234)
    chaos_client.get("/chaos", params={"error_rate": 0.5})
    codes = [chaos_client.get("/api/items").status_code for _ in range(200)]
    errors = codes.count(500)
    assert 60 < errors < 140 and codes.count(200) == 200 - errors


def test_healthz_and_metrics_are_exempt_from_chaos(chaos_client):
    chaos_client.get("/chaos", params={"error_rate": 1.0})
    assert chaos_client.get("/healthz").status_code == 200
    assert chaos_client.get("/metrics").status_code == 200


def test_latency_injection_is_visible_in_histogram(chaos_client):
    chaos_client.get("/chaos", params={"latency_ms": 120})
    start = time.perf_counter()
    assert chaos_client.get("/api/items").status_code == 200
    assert time.perf_counter() - start >= 0.12
    assert sample(chaos_client, "http_request_duration_seconds_sum", route="/api/items") >= 0.12
    assert sample(chaos_client, "http_request_duration_seconds_bucket", route="/api/items", le="0.05") == 0.0


def test_reset_restores_normal_behaviour(chaos_client):
    chaos_client.get("/chaos", params={"error_rate": 1.0})
    assert chaos_client.delete("/chaos").json() == {"error_rate": 0.0, "latency_ms": 0}
    assert chaos_client.get("/api/items").status_code == 200


def test_chaos_gauges_reflect_settings(chaos_client):
    assert sample(chaos_client, "demo_chaos_enabled") == 1.0
    chaos_client.get("/chaos", params={"error_rate": 0.25, "latency_ms": 300})
    assert sample(chaos_client, "demo_chaos_error_rate") == 0.25
    assert sample(chaos_client, "demo_chaos_latency_milliseconds") == 300.0


@pytest.mark.parametrize("params", [{"error_rate": 1.5}, {"error_rate": -0.1}, {"latency_ms": -5},
                                    {"latency_ms": 10_001}, {"error_rate": "abc"}])
def test_chaos_parameters_validated(chaos_client, params):
    assert chaos_client.get("/chaos", params=params).status_code == 422

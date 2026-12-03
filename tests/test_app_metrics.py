"""Demo app: RED metrics exposed through /metrics."""
from __future__ import annotations

import pytest
from prometheus_client.parser import text_string_to_metric_families

from app.metrics import LATENCY_BUCKETS


def families(client) -> dict:
    resp = client.get("/metrics")
    assert resp.status_code == 200
    return {f.name: f for f in text_string_to_metric_families(resp.text)}


def sample(client, name: str, **labels) -> float | None:
    for fam in families(client).values():
        for s in fam.samples:
            if s.name == name and all(s.labels.get(k) == v for k, v in labels.items()):
                return s.value
    return None


def test_metrics_endpoint_content_type_and_parses(client):
    resp = client.get("/metrics")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/plain")
    assert list(text_string_to_metric_families(resp.text))  # raises on malformed exposition


def test_expected_metric_families_exist(client):
    client.get("/api/items")
    names = set(families(client))
    # the parser strips the _total suffix of counters
    assert {"http_requests", "http_request_duration_seconds", "http_requests_in_progress",
            "demo_orders_created", "demo_build_info", "demo_chaos_enabled"} <= names


def test_request_counter_has_method_route_status_labels(client):
    client.get("/api/items")
    fam = families(client)["http_requests"]
    labelsets = [s.labels for s in fam.samples if s.name == "http_requests_total"]
    assert {"method": "GET", "route": "/api/items", "status": "200"} in labelsets


def test_request_counter_increments(client):
    for _ in range(3):
        client.get("/api/items")
    assert sample(client, "http_requests_total", route="/api/items", status="200") == 3.0
    client.get("/api/items")
    assert sample(client, "http_requests_total", route="/api/items", status="200") == 4.0


def test_route_label_uses_template_not_raw_path(client):
    client.get("/api/items/1")
    client.get("/api/items/2")
    assert sample(client, "http_requests_total", route="/api/items/{item_id}", status="200") == 2.0
    routes = {s.labels["route"] for s in families(client)["http_requests"].samples if "route" in s.labels}
    assert "/api/items/1" not in routes


def test_404_for_unknown_path_is_counted_with_bounded_label(client):
    client.get("/does/not/exist/123")
    client.get("/does/not/exist/456")
    assert sample(client, "http_requests_total", route="unmatched", status="404") == 2.0


def test_client_error_status_recorded(client):
    assert client.get("/api/items/99").status_code == 404
    assert sample(client, "http_requests_total", route="/api/items/{item_id}", status="404") == 1.0


def test_validation_error_status_recorded(client):
    assert client.post("/api/orders", json={"product": "BAD NAME!"}).status_code == 422
    assert sample(client, "http_requests_total", route="/api/orders", status="422") == 1.0


def test_histogram_has_all_configured_buckets(client):
    client.get("/api/items")
    fam = families(client)["http_request_duration_seconds"]
    les = {s.labels["le"] for s in fam.samples
           if s.name.endswith("_bucket") and s.labels["route"] == "/api/items"}
    expected = {repr(b) for b in LATENCY_BUCKETS} | {"+Inf"}
    assert {str(float(x)) if x != "+Inf" else x for x in les} == {str(float(float(x))) if x != "+Inf" else x for x in expected}


def test_histogram_count_matches_requests_and_buckets_cumulative(client):
    for _ in range(5):
        client.get("/api/items")
    fam = families(client)["http_request_duration_seconds"]
    buckets = sorted(
        ((float(s.labels["le"]), s.value) for s in fam.samples
         if s.name.endswith("_bucket") and s.labels["route"] == "/api/items"))
    values = [v for _, v in buckets]
    assert values == sorted(values)                 # cumulative: non-decreasing
    assert values[-1] == 5.0                        # +Inf bucket == count
    assert sample(client, "http_request_duration_seconds_count", route="/api/items") == 5.0
    assert sample(client, "http_request_duration_seconds_sum", route="/api/items") > 0


def test_metrics_endpoint_does_not_count_itself(client):
    client.get("/metrics")
    client.get("/metrics")
    routes = {s.labels.get("route") for s in families(client)["http_requests"].samples}
    assert "/metrics" not in routes


def test_in_flight_gauge_returns_to_zero(client):
    for _ in range(4):
        client.get("/api/items")
    assert sample(client, "http_requests_in_progress") == 0.0


def test_in_flight_gauge_returns_to_zero_after_error(chaos_client):
    chaos_client.get("/chaos", params={"error_rate": 1.0})
    assert chaos_client.get("/api/items").status_code == 500
    assert sample(chaos_client, "http_requests_in_progress") == 0.0


def test_business_counter_increments_by_quantity(client):
    client.post("/api/orders", json={"product": "keyboard", "quantity": 2})
    client.post("/api/orders", json={"product": "keyboard", "quantity": 3})
    client.post("/api/orders", json={"product": "mouse"})
    assert sample(client, "demo_orders_created_total", product="keyboard") == 5.0
    assert sample(client, "demo_orders_created_total", product="mouse") == 1.0


def test_failed_order_does_not_increment_business_counter(client):
    client.post("/api/orders", json={"product": "keyboard", "quantity": 0})
    assert sample(client, "demo_orders_created_total", product="keyboard") is None


def test_build_info_gauge(make_client):
    from fastapi.testclient import TestClient
    from prometheus_client import CollectorRegistry
    from app.main import create_app
    c = TestClient(create_app(registry=CollectorRegistry(), chaos_enabled=False, version="9.9.9"))
    assert sample(c, "demo_build_info", version="9.9.9") == 1.0


@pytest.mark.parametrize("path,expected", [("/", 200), ("/healthz", 200), ("/api/items", 200), ("/api/items/1", 200)])
def test_basic_endpoints(client, path, expected):
    assert client.get(path).status_code == expected


def test_apps_do_not_share_registries(make_client):
    a, b = make_client(), make_client()
    a.get("/api/items")
    assert sample(a, "http_requests_total", route="/api/items") == 1.0
    assert sample(b, "http_requests_total", route="/api/items") is None

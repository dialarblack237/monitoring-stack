from __future__ import annotations

import json
import random
import threading
import urllib.request

import pytest

from loadgen import loadgen
from webhook_echo.server import EchoServer


@pytest.fixture
def echo():
    srv = EchoServer(("127.0.0.1", 0))
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def post(url, body: bytes):
    req = urllib.request.Request(url, data=body, method="POST", headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=5)


def test_echo_stores_alertmanager_payload(echo):
    payload = {"status": "firing", "alerts": [{"labels": {"alertname": "HighCPU"}}]}
    assert post(echo + "/critical", json.dumps(payload).encode()).status == 200
    stored = json.load(urllib.request.urlopen(echo + "/alerts"))
    assert stored == [{"path": "/critical", "payload": payload}]


def test_echo_rejects_invalid_json(echo):
    with pytest.raises(urllib.error.HTTPError) as e:
        post(echo + "/x", b"{not json")
    assert e.value.code == 400


def test_echo_healthz_and_404(echo):
    assert urllib.request.urlopen(echo + "/healthz").status == 200
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(echo + "/nope")
    assert e.value.code == 404


def test_pick_request_is_deterministic_and_valid():
    a = [loadgen.pick_request(random.Random(7)) for _ in range(5)]
    b = [loadgen.pick_request(random.Random(7)) for _ in range(5)]
    assert a == b
    for method, path, body in a:
        assert method in {"GET", "POST"} and path.startswith("/")
        assert (body is not None) == (method == "POST")


def test_pick_request_distribution_covers_all_routes():
    rng = random.Random(1)
    reqs = [loadgen.pick_request(rng) for _ in range(500)]
    paths = {p if not p.startswith("/api/items/") else "/api/items/{id}" for _, p, _ in reqs}
    assert paths == {"/api/items", "/api/items/{id}", "/api/orders", "/healthz"}


def test_loadgen_runs_against_a_server(echo):
    # the echo server answers 404/405 to these paths: we only check the generator counts responses
    stats = loadgen.run(echo, duration=0.5, rps=20, workers=2)
    assert stats["n"] > 0 and sum(stats["codes"].values()) == stats["n"]
    assert 0 not in stats["codes"]  # no connection errors

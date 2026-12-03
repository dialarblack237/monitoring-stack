#!/usr/bin/env python3
"""Tiny dependency-free load generator for the demo app.

Example:  python loadgen/loadgen.py --url http://localhost:8000 --duration 60 --rps 20
"""
from __future__ import annotations

import argparse
import json
import random
import threading
import time
import urllib.error
import urllib.request
from collections import Counter

PRODUCTS = ["keyboard", "mouse", "monitor", "dock"]
# (weight, method, path, json body factory)
ROUTES = [
    (50, "GET", "/api/items", None),
    (25, "GET", "/api/items/{id}", None),  # id 1..3 exist; 4..5 give 404 to produce a realistic 4xx share
    (15, "POST", "/api/orders", "order"),
    (10, "GET", "/healthz", None),
]


def pick_request(rng: random.Random) -> tuple[str, str, bytes | None]:
    """Choose one weighted request: returns (method, path, body)."""
    weights = [r[0] for r in ROUTES]
    _, method, path, body = rng.choices(ROUTES, weights=weights, k=1)[0]
    path = path.replace("{id}", str(rng.randint(1, 5)))
    data = None
    if body == "order":
        data = json.dumps({"product": rng.choice(PRODUCTS), "quantity": rng.randint(1, 3)}).encode()
    return method, path, data


def worker(base_url, deadline, interval, stats, lock, seed):
    rng = random.Random(seed)
    next_at = time.monotonic()
    while time.monotonic() < deadline:
        method, path, data = pick_request(rng)
        req = urllib.request.Request(base_url + path, data=data, method=method)
        if data:
            req.add_header("Content-Type", "application/json")
        started = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                code = resp.status
        except urllib.error.HTTPError as exc:
            code = exc.code
        except Exception:
            code = 0  # connection error
        elapsed = time.monotonic() - started
        with lock:
            stats["codes"][code] += 1
            stats["latency_sum"] += elapsed
            stats["n"] += 1
        next_at += interval
        delay = next_at - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        else:
            next_at = time.monotonic()


def run(base_url: str, duration: float, rps: float, workers: int) -> dict:
    stats = {"codes": Counter(), "latency_sum": 0.0, "n": 0}
    lock = threading.Lock()
    deadline = time.monotonic() + duration
    interval = workers / rps if rps > 0 else 0.0
    threads = [
        threading.Thread(target=worker, args=(base_url.rstrip("/"), deadline, interval, stats, lock, i), daemon=True)
        for i in range(workers)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return stats


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--url", default="http://localhost:8000")
    p.add_argument("--duration", type=float, default=30, help="seconds")
    p.add_argument("--rps", type=float, default=10, help="target total requests per second")
    p.add_argument("--workers", type=int, default=4)
    args = p.parse_args(argv)
    stats = run(args.url, args.duration, args.rps, args.workers)
    n = stats["n"]
    print(f"requests: {n}  avg latency: {1000 * stats['latency_sum'] / max(n, 1):.1f} ms")
    for code, count in sorted(stats["codes"].items()):
        print(f"  status {code}: {count}")
    return 0 if n else 1


if __name__ == "__main__":
    raise SystemExit(main())

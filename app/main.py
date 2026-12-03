"""Demo FastAPI service exposing RED metrics and an opt-in chaos endpoint.

Run:  uvicorn app.main:app --host 0.0.0.0 --port 8000
Chaos is OFF unless the environment variable CHAOS_ENABLED is "true" (or "1").
"""
from __future__ import annotations

import asyncio
import os
import random
import time
from dataclasses import dataclass, field

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, generate_latest
from pydantic import BaseModel, Field

from .metrics import Metrics

MAX_LATENCY_MS = 10_000
UNMATCHED_ROUTE = "unmatched"  # bounded label value for 404s: never use raw paths as labels
METRICS_PATH = "/metrics"

ITEMS = {
    1: {"id": 1, "name": "keyboard", "price": 49.9},
    2: {"id": 2, "name": "mouse", "price": 19.5},
    3: {"id": 3, "name": "monitor", "price": 189.0},
}


def env_flag(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class ChaosState:
    enabled: bool = False
    error_rate: float = 0.0
    latency_ms: int = 0
    rng: random.Random = field(default_factory=random.Random)

    def reset(self) -> None:
        self.error_rate = 0.0
        self.latency_ms = 0


class OrderIn(BaseModel):
    product: str = Field(min_length=1, max_length=40, pattern=r"^[a-z0-9_-]+$")
    quantity: int = Field(default=1, ge=1, le=100)


def create_app(
    registry: CollectorRegistry | None = None,
    chaos_enabled: bool | None = None,
    version: str | None = None,
) -> FastAPI:
    """Application factory. Each call gets its own registry unless one is supplied."""
    metrics = Metrics(registry, version=version or os.environ.get("APP_VERSION", "dev"))
    chaos = ChaosState(enabled=env_flag("CHAOS_ENABLED") if chaos_enabled is None else chaos_enabled)
    metrics.chaos_enabled.set(1 if chaos.enabled else 0)

    app = FastAPI(title="monitoring-stack demo app", version=version or "dev")
    app.state.metrics = metrics
    app.state.chaos = chaos

    def sync_chaos_gauges() -> None:
        metrics.chaos_error_rate.set(chaos.error_rate)
        metrics.chaos_latency_ms.set(chaos.latency_ms)

    @app.middleware("http")
    async def instrument(request: Request, call_next):
        if request.url.path == METRICS_PATH:
            return await call_next(request)
        start = time.perf_counter()
        metrics.in_progress.inc()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
        except Exception:  # unhandled error: count it as a 500 instead of losing the sample
            response = JSONResponse({"detail": "internal error"}, status_code=500)
            status = 500
        finally:
            metrics.in_progress.dec()
        route = request.scope.get("route")
        route_path = getattr(route, "path", None) or UNMATCHED_ROUTE
        elapsed = time.perf_counter() - start
        metrics.requests_total.labels(request.method, route_path, str(status)).inc()
        metrics.request_duration.labels(request.method, route_path).observe(elapsed)
        return response

    async def apply_chaos() -> None:
        """Inject latency and/or a 500 on business routes when chaos is configured."""
        if not chaos.enabled:
            return
        if chaos.latency_ms:
            await asyncio.sleep(chaos.latency_ms / 1000.0)
        if chaos.error_rate and chaos.rng.random() < chaos.error_rate:
            raise HTTPException(status_code=500, detail="chaos: injected error")

    @app.get("/")
    async def index() -> dict:
        return {"service": "monitoring-stack-demo", "chaos_enabled": chaos.enabled}

    @app.get("/healthz")
    async def healthz() -> dict:
        return {"status": "ok"}  # never subject to chaos: used by the blackbox probe and healthcheck

    @app.get("/api/items")
    async def list_items() -> list:
        await apply_chaos()
        return list(ITEMS.values())

    @app.get("/api/items/{item_id}")
    async def get_item(item_id: int) -> dict:
        await apply_chaos()
        item = ITEMS.get(item_id)
        if item is None:
            raise HTTPException(status_code=404, detail="item not found")
        return item

    @app.post("/api/orders", status_code=201)
    async def create_order(order: OrderIn) -> dict:
        await apply_chaos()
        metrics.orders_total.labels(product=order.product).inc(order.quantity)
        return {"status": "created", "product": order.product, "quantity": order.quantity}

    @app.api_route("/chaos", methods=["GET", "POST"])
    async def set_chaos(
        error_rate: float = Query(0.0, ge=0.0, le=1.0, description="probability 0..1 of a 500"),
        latency_ms: int = Query(0, ge=0, le=MAX_LATENCY_MS, description="extra latency per request"),
    ) -> dict:
        if not chaos.enabled:
            raise HTTPException(status_code=403, detail="chaos is disabled; start with CHAOS_ENABLED=true")
        chaos.error_rate = error_rate
        chaos.latency_ms = latency_ms
        sync_chaos_gauges()
        return {"error_rate": chaos.error_rate, "latency_ms": chaos.latency_ms}

    @app.delete("/chaos")
    async def reset_chaos() -> dict:
        if not chaos.enabled:
            raise HTTPException(status_code=403, detail="chaos is disabled; start with CHAOS_ENABLED=true")
        chaos.reset()
        sync_chaos_gauges()
        return {"error_rate": 0.0, "latency_ms": 0}

    @app.get(METRICS_PATH, include_in_schema=False)
    async def prometheus_metrics() -> Response:
        return Response(generate_latest(metrics.registry), media_type=CONTENT_TYPE_LATEST)

    return app


app = create_app()

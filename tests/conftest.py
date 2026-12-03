from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient
from prometheus_client import CollectorRegistry

from app.main import create_app

ROOT = Path(__file__).resolve().parent.parent


def load_yaml(rel: str):
    return yaml.safe_load((ROOT / rel).read_text(encoding="utf-8"))


@pytest.fixture
def make_client():
    def _make(chaos_enabled: bool = False) -> TestClient:
        return TestClient(create_app(registry=CollectorRegistry(), chaos_enabled=chaos_enabled))
    return _make


@pytest.fixture
def client(make_client):
    return make_client(False)


@pytest.fixture
def chaos_client(make_client):
    return make_client(True)

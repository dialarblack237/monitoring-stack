from __future__ import annotations

import json
import re
import subprocess
import sys

import pytest

from tests.conftest import ROOT, load_yaml
from tests.promql_utils import metric_names, recording_rules
from tools.known_metrics import all_exporter_metrics
from tests.test_prometheus_config import app_metric_names

DASH_DIR = ROOT / "grafana" / "dashboards"
DASHBOARDS = sorted(DASH_DIR.glob("*.json"))
KNOWN = app_metric_names() | all_exporter_metrics() | {r["record"] for r in recording_rules()}


def test_expected_dashboards_exist():
    titles = {json.loads(p.read_text())["title"] for p in DASHBOARDS}
    assert titles == {"Service RED", "Host"}


@pytest.mark.parametrize("path", DASHBOARDS, ids=lambda p: p.name)
def test_dashboard_json_structure(path):
    d = json.loads(path.read_text())
    assert d["uid"] and d["title"] and d["panels"]
    for p in d["panels"]:
        assert {"id", "title", "type", "gridPos", "targets"} <= set(p)
        g = p["gridPos"]
        assert 0 <= g["x"] and g["x"] + g["w"] <= 24 and g["w"] > 0 and g["h"] > 0


@pytest.mark.parametrize("path", DASHBOARDS, ids=lambda p: p.name)
def test_panel_ids_unique(path):
    ids = [p["id"] for p in json.loads(path.read_text())["panels"]]
    assert len(ids) == len(set(ids))


def test_dashboard_uids_unique():
    uids = [json.loads(p.read_text())["uid"] for p in DASHBOARDS]
    assert len(uids) == len(set(uids))


@pytest.mark.parametrize("path", DASHBOARDS, ids=lambda p: p.name)
def test_panels_do_not_overlap(path):
    cells = {}
    for p in json.loads(path.read_text())["panels"]:
        g = p["gridPos"]
        for x in range(g["x"], g["x"] + g["w"]):
            for y in range(g["y"], g["y"] + g["h"]):
                assert (x, y) not in cells, f"{p['title']} overlaps {cells[(x, y)]}"
                cells[(x, y)] = p["title"]


@pytest.mark.parametrize("path", DASHBOARDS, ids=lambda p: p.name)
def test_dashboard_queries_parse_and_use_known_metrics(path):
    import promql_parser
    for p in json.loads(path.read_text())["panels"]:
        for t in p["targets"]:
            expr = t["expr"]
            promql_parser.parse(expr)
            assert not (metric_names(expr) - KNOWN), (p["title"], metric_names(expr) - KNOWN)


@pytest.mark.parametrize("path", DASHBOARDS, ids=lambda p: p.name)
def test_datasource_uid_matches_provisioned_datasource(path):
    uid = load_yaml("grafana/provisioning/datasources/datasource.yml")["datasources"][0]["uid"]
    assert uid == "prometheus"
    for p in json.loads(path.read_text())["panels"]:
        assert p["datasource"]["uid"] == uid
        assert all(t["datasource"]["uid"] == uid for t in p["targets"])


def test_committed_dashboards_match_generator():
    from tools import gen_dashboards as g
    assert json.loads((DASH_DIR / "service-red.json").read_text()) == g.service_red()
    assert json.loads((DASH_DIR / "host.json").read_text()) == g.host()


def test_dashboard_provider_path_matches_compose_mount():
    path = load_yaml("grafana/provisioning/dashboards/dashboards.yml")["providers"][0]["options"]["path"]
    vols = load_yaml("docker-compose.yml")["services"]["grafana"]["volumes"]
    assert any(v.split(":")[1] == path for v in vols)


# --- docker compose consistency -----------------------------------------------------------

COMPOSE = load_yaml("docker-compose.yml")


def test_expected_services():
    assert {"app", "prometheus", "alertmanager", "grafana", "node-exporter", "cadvisor",
            "blackbox-exporter", "webhook-echo"} <= set(COMPOSE["services"])


def test_every_bind_mount_source_exists():
    for name, svc in COMPOSE["services"].items():
        for v in svc.get("volumes", []):
            src = v.split(":")[0]
            if src.startswith("./"):
                assert (ROOT / src).exists(), f"{name}: {src}"


def test_build_contexts_and_dockerfiles_exist():
    for name, svc in COMPOSE["services"].items():
        b = svc.get("build")
        if b:
            assert (ROOT / b["context"] / b["dockerfile"]).is_file(), name


def test_named_volumes_declared():
    declared = set(COMPOSE["volumes"])
    for svc in COMPOSE["services"].values():
        for v in svc.get("volumes", []):
            src = v.split(":")[0]
            if not src.startswith(("./", "/")):
                assert src in declared


def test_depends_on_references_services():
    for svc in COMPOSE["services"].values():
        for dep in svc.get("depends_on", []):
            assert dep in COMPOSE["services"]


def test_chaos_is_off_by_default_in_compose():
    assert COMPOSE["services"]["app"]["environment"]["CHAOS_ENABLED"] == "${CHAOS_ENABLED:-false}"


def test_ports_bound_to_localhost_only():
    for svc in COMPOSE["services"].values():
        for p in svc.get("ports", []):
            assert p.startswith("127.0.0.1:"), p


def test_images_are_pinned():
    for name, svc in COMPOSE["services"].items():
        if "image" in svc:
            assert re.search(r":v?\d", svc["image"]), f"{name} uses an unpinned image"


def test_env_example_has_no_real_secret_and_covers_compose_vars():
    text = (ROOT / ".env.example").read_text()
    for var in ("GRAFANA_ADMIN_PASSWORD", "CHAOS_ENABLED"):
        assert var in text
    assert "change-me" in text


def test_requirements_are_pinned():
    for f in ("requirements.txt", "requirements-dev.txt"):
        for line in (ROOT / f).read_text().splitlines():
            if line.strip() and not line.startswith(("#", "-r")):
                assert "==" in line, line


def test_ci_workflow_mentions_promtool_and_compose_config():
    ci = load_yaml(".github/workflows/ci.yml")
    text = (ROOT / ".github/workflows/ci.yml").read_text()
    assert "promtool check rules" in text and "promtool check config" in text
    assert "docker compose config" in text
    assert "pytest" in text and ci["jobs"]

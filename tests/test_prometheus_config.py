"""Static validation of Prometheus config and rules.

Every expression is parsed with the real PromQL grammar (promql-parser, a Rust port of the
upstream parser). This is NOT promtool: it does not check function semantics beyond the
grammar/type rules the parser implements, nor annotation templates.
"""
from __future__ import annotations

import re
from collections import Counter

import pytest
import yaml

from app.main import create_app
from tests.conftest import ROOT, load_yaml
from tests.promql_utils import alert_rules, all_rules, metric_names, parse, recording_rules, rule_files
from tools import slo_math
from tools.known_metrics import all_exporter_metrics
from prometheus_client import CollectorRegistry

REQUIRED_LABELS = {"severity"}
REQUIRED_ANNOTATIONS = {"summary", "description", "runbook_url"}
SEVERITIES = {"critical", "warning", "info"}
EXPECTED_ALERTS = {"HighErrorRate", "HighLatencyP95", "InstanceDown", "HighCPU", "HighMemory",
                   "DiskWillFillIn4h", "SSLCertExpiringSoon",
                   "ErrorBudgetBurnFast", "ErrorBudgetBurnSlow", "ErrorBudgetBurnTicket"}


def app_metric_names() -> set[str]:
    """Every series name the demo app can expose, from the registry's declared families
    (so labelled metrics with no observations yet, like the orders counter, are included)."""
    app = create_app(registry=CollectorRegistry(), chaos_enabled=True)
    suffixes = {"counter": ["_total", "_created"], "histogram": ["_bucket", "_sum", "_count"], "gauge": []}
    names = set()
    for fam in app.state.metrics.registry.collect():
        names.add(fam.name)
        names.update(fam.name + sfx for sfx in suffixes.get(fam.type, []))
    return names


KNOWN = app_metric_names() | all_exporter_metrics() | {r["record"] for r in recording_rules()}


def test_all_yaml_files_parse():
    files = [p for ext in ("*.yml", "*.yaml") for p in ROOT.rglob(ext)
             if not any(part in {"venv", ".venv", ".git"} for part in p.parts)]
    assert len(files) >= 10
    for f in files:
        assert yaml.safe_load(f.read_text(encoding="utf-8")) is not None, f


def test_rule_files_found():
    assert len(rule_files()) == 4


def test_prometheus_global_and_rule_files():
    cfg = load_yaml("prometheus/prometheus.yml")
    assert cfg["global"]["scrape_interval"] and cfg["global"]["evaluation_interval"]
    assert cfg["rule_files"] == ["/etc/prometheus/rules/*.yml"]
    targets = cfg["alerting"]["alertmanagers"][0]["static_configs"][0]["targets"]
    assert targets == ["alertmanager:9093"]


def test_scrape_jobs_unique_and_complete():
    jobs = [j["job_name"] for j in load_yaml("prometheus/prometheus.yml")["scrape_configs"]]
    assert len(jobs) == len(set(jobs))
    assert {"prometheus", "demo-app", "node-exporter", "cadvisor", "alertmanager",
            "blackbox-http", "blackbox-tls"} <= set(jobs)


def test_blackbox_jobs_use_modules_defined_in_blackbox_yml():
    modules = set(load_yaml("blackbox/blackbox.yml")["modules"])
    for job in load_yaml("prometheus/prometheus.yml")["scrape_configs"]:
        if job.get("metrics_path") == "/probe":
            assert set(job["params"]["module"]) <= modules
            assert any(rc.get("replacement") == "blackbox-exporter:9115" for rc in job["relabel_configs"])


def test_scrape_targets_match_compose_services():
    services = set(load_yaml("docker-compose.yml")["services"])
    for job in load_yaml("prometheus/prometheus.yml")["scrape_configs"]:
        if job.get("metrics_path") == "/probe":
            continue
        for sc in job["static_configs"]:
            for t in sc["targets"]:
                host = t.split(":")[0]
                assert host == "localhost" or host in services, (job["job_name"], t)


@pytest.mark.parametrize("rule", [r for _, r in all_rules()], ids=lambda r: r.get("alert") or r.get("record"))
def test_every_expression_parses_with_real_promql_parser(rule):
    parse(rule["expr"])


def test_parser_rejects_broken_expression():
    with pytest.raises(Exception):
        parse("sum(rate(http_requests_total[5m])")


def test_alert_names_unique():
    names = [r["alert"] for r in alert_rules()]
    assert [n for n, c in Counter(names).items() if c > 1] == []


def test_expected_alerts_present():
    assert {r["alert"] for r in alert_rules()} == EXPECTED_ALERTS


@pytest.mark.parametrize("rule", alert_rules(), ids=lambda r: r["alert"])
def test_alert_has_required_fields(rule):
    assert REQUIRED_LABELS <= set(rule["labels"])
    assert rule["labels"]["severity"] in SEVERITIES
    assert REQUIRED_ANNOTATIONS <= set(rule["annotations"])
    assert all(str(rule["annotations"][k]).strip() for k in REQUIRED_ANNOTATIONS)
    assert re.fullmatch(r"\d+[smhd]", str(rule["for"])), "alert needs an explicit 'for'"


@pytest.mark.parametrize("rule", alert_rules(), ids=lambda r: r["alert"])
def test_alert_runbook_exists_and_url_points_to_it(rule):
    name = rule["alert"]
    assert (ROOT / "docs" / "runbooks" / f"{name}.md").is_file()
    assert rule["annotations"]["runbook_url"].endswith(f"docs/runbooks/{name}.md")
    assert rule["annotations"]["runbook_url"].startswith("https://")


@pytest.mark.parametrize("rule", alert_rules(), ids=lambda r: r["alert"])
def test_annotation_templates_balanced(rule):
    for text in list(rule["annotations"].values()):
        assert text.count("{{") == text.count("}}")


@pytest.mark.parametrize("rule", [r for _, r in all_rules()], ids=lambda r: r.get("alert") or r.get("record"))
def test_expression_brackets_balanced(rule):
    expr = re.sub(r'"[^"]*"', '""', rule["expr"])  # ignore brackets inside string literals
    for o, c in ("()", "[]", "{}"):
        assert expr.count(o) == expr.count(c)


@pytest.mark.parametrize("rule", [r for _, r in all_rules()], ids=lambda r: r.get("alert") or r.get("record"))
def test_referenced_metrics_exist(rule):
    unknown = metric_names(rule["expr"]) - KNOWN
    assert not unknown, f"unknown metrics {unknown}: add to app or tools/known_metrics.py"


def test_recording_rule_names_unique_and_follow_convention():
    names = [r["record"] for r in recording_rules()]
    assert len(names) == len(set(names))
    assert all(re.fullmatch(r"[a-z_]+(:[a-z0-9_]+){2}", n) for n in names), names


def test_rules_use_histogram_quantile_for_p95_and_p99():
    exprs = {r["record"]: r["expr"] for r in recording_rules()}
    assert "histogram_quantile(0.95" in exprs["job:http_request_duration_seconds:p95_5m"]
    assert "histogram_quantile(0.99" in exprs["job:http_request_duration_seconds:p99_5m"]
    assert "_bucket" in exprs["job:http_request_duration_seconds:p95_5m"]


def test_disk_alert_uses_predict_linear_over_4h():
    rule = next(r for r in alert_rules() if r["alert"] == "DiskWillFillIn4h")
    assert "predict_linear" in rule["expr"] and "4 * 3600" in rule["expr"]


def test_ssl_alert_uses_blackbox_metric():
    rule = next(r for r in alert_rules() if r["alert"] == "SSLCertExpiringSoon")
    assert "probe_ssl_earliest_cert_expiry" in rule["expr"]


def test_alert_inputs_that_are_recording_rules_exist_in_the_rule_set():
    recorded = {r["record"] for r in recording_rules()}
    for rule in alert_rules():
        for name in metric_names(rule["expr"]):
            if ":" in name:
                assert name in recorded, (rule["alert"], name)


# --- SLO burn-rate rules versus the documented maths -------------------------------------

BURN = {"ErrorBudgetBurnFast": (14.4, "1h", "5m"), "ErrorBudgetBurnSlow": (6.0, "6h", "30m"),
        "ErrorBudgetBurnTicket": (1.0, "3d", "6h")}


@pytest.mark.parametrize("alert,spec", BURN.items())
def test_burn_alert_thresholds_and_windows(alert, spec):
    burn, long_w, short_w = spec
    expr = next(r["expr"] for r in alert_rules() if r["alert"] == alert)
    thresholds = [float(a) * float(b) for a, b in re.findall(r"\(([\d.]+) \* ([\d.]+)\)", expr)]
    assert len(thresholds) == 2
    assert all(t == pytest.approx(slo_math.error_ratio_threshold(burn, 0.999)) for t in thresholds)
    assert f"rate{long_w}" in expr and f"rate{short_w}" in expr


def test_burn_windows_in_code_match_alert_rules():
    assert [(b, f"{int(l)}h" if l < 72 else f"{int(l // 24)}d") for l, _, b, _ in slo_math.WINDOWS] == \
        [(b, lw) for b, lw, _ in BURN.values()]


def test_burn_window_error_ratios_are_recorded():
    recorded = {r["record"] for r in recording_rules()}
    for w in ("5m", "30m", "1h", "6h", "3d"):
        assert f"job:http_request_error_ratio:rate{w}" in recorded

from __future__ import annotations

import re

import pytest

from tests.conftest import load_yaml
from tests.promql_utils import alert_rules

CFG = load_yaml("alertmanager/alertmanager.yml")
MATCHER = re.compile(r'^\s*[a-zA-Z_][a-zA-Z0-9_]*\s*(=~|!~|!=|=)\s*("?)[^"]*\2\s*$')


def walk_routes(route):
    yield route
    for child in route.get("routes", []):
        yield from walk_routes(child)


def test_receiver_names_unique():
    names = [r["name"] for r in CFG["receivers"]]
    assert len(names) == len(set(names))


def test_all_routes_reference_existing_receivers():
    names = {r["name"] for r in CFG["receivers"]}
    for route in walk_routes(CFG["route"]):
        assert route["receiver"] in names


def test_root_route_has_grouping_and_timers():
    r = CFG["route"]
    assert "alertname" in r["group_by"]
    for key in ("group_wait", "group_interval", "repeat_interval"):
        assert re.fullmatch(r"\d+[smh]", r[key])


def test_routing_by_severity_covers_every_alert_severity():
    routed = {}
    for route in CFG["route"]["routes"]:
        for m in route["matchers"]:
            key, val = re.match(r'(\w+)="?([^"]+)"?', m).groups()
            if key == "severity":
                routed[val] = route["receiver"]
    used = {r["labels"]["severity"] for r in alert_rules()}
    assert used <= set(routed)
    assert routed["critical"] != routed["warning"]


@pytest.mark.parametrize("route", list(walk_routes(CFG["route"])))
def test_route_matchers_syntax(route):
    for m in route.get("matchers", []):
        assert MATCHER.match(m), m


def test_inhibit_rules_valid():
    rules = CFG["inhibit_rules"]
    assert rules
    for rule in rules:
        assert rule["source_matchers"] and rule["target_matchers"]
        for m in rule["source_matchers"] + rule["target_matchers"]:
            assert MATCHER.match(m), m
        assert rule["equal"], "inhibit rule without 'equal' would suppress across unrelated alerts"
        assert all(isinstance(e, str) for e in rule["equal"])


def test_inhibit_alertnames_reference_real_alerts():
    names = {r["alert"] for r in alert_rules()}
    for rule in CFG["inhibit_rules"]:
        for m in rule["source_matchers"] + rule["target_matchers"]:
            key, op, val = re.match(r'(\w+)(=~|=)"?([^"]+)"?', m).groups()
            if key == "alertname":
                for v in val.split("|"):
                    assert v in names


def test_webhook_receivers_target_the_echo_service():
    compose = load_yaml("docker-compose.yml")["services"]
    for r in CFG["receivers"]:
        for wc in r.get("webhook_configs", []):
            assert wc["url"].startswith("http://webhook-echo:5001/")
    assert "webhook-echo" in compose and "webhook-echo" in compose["alertmanager"]["depends_on"]


def test_no_real_secrets_in_active_config():
    text = open(__import__("tests.conftest", fromlist=["ROOT"]).ROOT / "alertmanager/alertmanager.yml").read()
    active = "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#"))
    assert "hooks.slack.com" not in active and "auth_password:" not in active
    assert "slack_configs" not in active and "email_configs" not in active


def test_slack_and_email_examples_present_but_commented():
    from tests.conftest import ROOT
    text = (ROOT / "alertmanager/alertmanager.yml").read_text()
    assert "# - name: slack-oncall" in text and "# - name: email-team" in text

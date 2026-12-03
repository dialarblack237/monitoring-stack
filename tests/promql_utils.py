"""Helpers: parse PromQL with the real promql-parser and extract the metric names used."""
from __future__ import annotations

import promql_parser

from tests.conftest import ROOT, load_yaml


def parse(expr: str):
    return promql_parser.parse(expr)


def metric_names(expr: str) -> set[str]:
    names: set[str] = set()

    def visit(node):
        if type(node).__name__ == "VectorSelector" and node.name:
            names.add(node.name)

    promql_parser.walk(parse(expr), visit)
    return names


def rule_files() -> list[str]:
    return sorted(str(p.relative_to(ROOT)) for p in (ROOT / "prometheus" / "rules").glob("*.yml"))


def all_rules() -> list[tuple[str, dict]]:
    """(file, rule) for every rule in every rule file."""
    out = []
    for f in rule_files():
        for group in load_yaml(f)["groups"]:
            for rule in group["rules"]:
                out.append((f, rule))
    return out


def alert_rules() -> list[dict]:
    return [r for _, r in all_rules() if "alert" in r]


def recording_rules() -> list[dict]:
    return [r for _, r in all_rules() if "record" in r]

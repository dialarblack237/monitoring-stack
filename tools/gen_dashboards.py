"""Generate the Grafana dashboards in grafana/dashboards/*.json.

The JSON files are committed (Grafana provisions plain files), and a test asserts they are
identical to this generator's output, so edit this file and re-run:  python -m tools.gen_dashboards
"""
from __future__ import annotations

import json
from pathlib import Path

DS = {"type": "prometheus", "uid": "prometheus"}
OUT = Path(__file__).resolve().parent.parent / "grafana" / "dashboards"


def target(expr: str, legend: str = "", ref: str = "A") -> dict:
    return {"datasource": DS, "expr": expr, "legendFormat": legend, "refId": ref}


def panel(pid: int, title: str, kind: str, x: int, y: int, w: int, h: int, targets: list, unit: str = "short",
          description: str = "", thresholds: list | None = None) -> dict:
    p = {
        "id": pid,
        "title": title,
        "type": kind,
        "description": description,
        "datasource": DS,
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "targets": targets,
        "fieldConfig": {"defaults": {"unit": unit}, "overrides": []},
    }
    if thresholds:
        p["fieldConfig"]["defaults"]["thresholds"] = {
            "mode": "absolute",
            "steps": [{"color": c, "value": v} for c, v in thresholds],
        }
    return p


def dashboard(uid: str, title: str, panels: list, tags: list) -> dict:
    return {
        "uid": uid,
        "title": title,
        "tags": tags,
        "schemaVersion": 39,
        "version": 1,
        "editable": False,
        "refresh": "10s",
        "time": {"from": "now-30m", "to": "now"},
        "timezone": "browser",
        "templating": {"list": []},
        "annotations": {"list": []},
        "panels": panels,
    }


def service_red() -> dict:
    sel = 'job="demo-app"'
    panels = [
        panel(1, "Request rate (req/s)", "stat", 0, 0, 6, 4,
              [target(f"job:http_requests:rate5m{{{sel}}}", "req/s")], "reqps"),
        panel(2, "Error ratio (5xx, 5m)", "stat", 6, 0, 6, 4,
              [target(f"job:http_request_error_ratio:rate5m{{{sel}}}", "errors")], "percentunit",
              "Alert HighErrorRate fires above 5%.", [("green", None), ("orange", 0.01), ("red", 0.05)]),
        panel(3, "p95 latency (5m)", "stat", 12, 0, 6, 4,
              [target(f"job:http_request_duration_seconds:p95_5m{{{sel}}}", "p95")], "s",
              "Alert HighLatencyP95 fires above 0.5s.", [("green", None), ("orange", 0.25), ("red", 0.5)]),
        panel(4, "In-flight requests", "stat", 18, 0, 6, 4,
              [target(f"sum(http_requests_in_progress{{{sel}}})", "in flight")]),
        panel(5, "Requests by route", "timeseries", 0, 4, 12, 8,
              [target("job_route:http_requests:rate5m", "{{route}}")], "reqps"),
        panel(6, "Requests by status code", "timeseries", 12, 4, 12, 8,
              [target(f"sum by (status) (rate(http_requests_total{{{sel}}}[5m]))", "{{status}}")], "reqps"),
        panel(7, "Latency p95 / p99", "timeseries", 0, 12, 12, 8,
              [target(f"job:http_request_duration_seconds:p95_5m{{{sel}}}", "p95"),
               target(f"job:http_request_duration_seconds:p99_5m{{{sel}}}", "p99", "B")], "s"),
        panel(8, "p95 latency by route", "timeseries", 12, 12, 12, 8,
              [target("job_route:http_request_duration_seconds:p95_5m", "{{route}}")], "s"),
        panel(9, "Orders created (business metric)", "timeseries", 0, 20, 12, 8,
              [target("sum by (product) (rate(demo_orders_created_total[5m]))", "{{product}}")], "ops"),
        panel(10, "Chaos settings", "timeseries", 12, 20, 12, 8,
              [target("demo_chaos_error_rate", "error rate"),
               target("demo_chaos_latency_milliseconds", "latency ms", "B"),
               target("demo_chaos_enabled", "enabled", "C")]),
        panel(11, "Error budget burn rate (1h, SLO 99.9%)", "timeseries", 0, 28, 12, 8,
              [target(f"job:http_request_error_ratio:rate1h{{{sel}}} / 0.001", "burn rate 1h"),
               target(f"job:http_request_error_ratio:rate6h{{{sel}}} / 0.001", "burn rate 6h", "B")], "short",
              "1.0 = spending budget exactly at the SLO rate; alerts at 14.4 and 6."),
        panel(12, "Latency heatmap", "heatmap", 12, 28, 12, 8,
              [{**target("sum by (le) (increase(http_request_duration_seconds_bucket[1m]))", "{{le}}"),
                "format": "heatmap"}], "s"),
    ]
    return dashboard("service-red", "Service RED", panels, ["red", "demo-app"])


def host() -> dict:
    panels = [
        panel(1, "CPU utilisation", "timeseries", 0, 0, 12, 8,
              [target("instance:node_cpu_utilisation:ratio_rate5m", "{{instance}}")], "percentunit",
              "Alert HighCPU fires above 85% for 10m."),
        panel(2, "Memory utilisation", "timeseries", 12, 0, 12, 8,
              [target("instance:node_memory_utilisation:ratio", "{{instance}}")], "percentunit",
              "Alert HighMemory fires above 90% for 10m."),
        panel(3, "Load average (1m)", "timeseries", 0, 8, 8, 8,
              [target("node_load1", "{{instance}}")]),
        panel(4, "Filesystem free space", "timeseries", 8, 8, 8, 8,
              [target('node_filesystem_avail_bytes{fstype!~"tmpfs|overlay|squashfs|ramfs"}', "{{mountpoint}}")], "bytes"),
        panel(5, "Disk predicted free in 4h", "timeseries", 16, 8, 8, 8,
              [target('predict_linear(node_filesystem_avail_bytes{fstype!~"tmpfs|overlay|squashfs|ramfs"}[1h], 4 * 3600)',
                      "{{mountpoint}}")], "bytes", "Negative values trigger DiskWillFillIn4h."),
        panel(6, "Network receive / transmit", "timeseries", 0, 16, 12, 8,
              [target('sum by (instance) (rate(node_network_receive_bytes_total{device!="lo"}[5m]))', "rx {{instance}}"),
               target('sum by (instance) (rate(node_network_transmit_bytes_total{device!="lo"}[5m]))', "tx {{instance}}", "B")],
              "Bps"),
        panel(7, "Container CPU (cAdvisor)", "timeseries", 12, 16, 12, 8,
              [target('sum by (name) (rate(container_cpu_usage_seconds_total{name!=""}[5m]))', "{{name}}")], "short"),
        panel(8, "Container memory (cAdvisor)", "timeseries", 0, 24, 12, 8,
              [target('sum by (name) (container_memory_working_set_bytes{name!=""})', "{{name}}")], "bytes"),
        panel(9, "Targets up", "stat", 12, 24, 6, 8,
              [target("count(up == 1)", "up"), target("count(up == 0)", "down", "B")]),
        panel(10, "TLS certificate days left", "stat", 18, 24, 6, 8,
              [target("(probe_ssl_earliest_cert_expiry - time()) / 86400", "{{instance}}")], "d",
              "Alert SSLCertExpiringSoon fires below 14 days.", [("red", None), ("orange", 14), ("green", 30)]),
    ]
    return dashboard("host", "Host", panels, ["host", "node-exporter", "cadvisor"])


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, dash in (("service-red.json", service_red()), ("host.json", host())):
        (OUT / name).write_text(json.dumps(dash, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print("wrote", OUT / name)


if __name__ == "__main__":
    main()

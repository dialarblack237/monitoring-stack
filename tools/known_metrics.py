"""Documented metrics of third-party exporters that rules/dashboards reference.

Source: the exporters' own documentation/READMEs (node_exporter, cAdvisor, blackbox_exporter and
Prometheus' synthetic scrape series). Because no exporter is run in this repo's tests, this list
is the contract the config tests check against: if you use a new exporter metric, add it here.
"""
EXPORTER_METRICS: dict[str, set[str]] = {
    "prometheus (synthetic)": {"up", "scrape_duration_seconds", "ALERTS", "ALERTS_FOR_STATE"},
    "node_exporter": {
        "node_cpu_seconds_total",
        "node_memory_MemAvailable_bytes",
        "node_memory_MemTotal_bytes",
        "node_filesystem_avail_bytes",
        "node_filesystem_size_bytes",
        "node_load1",
        "node_network_receive_bytes_total",
        "node_network_transmit_bytes_total",
    },
    "cadvisor": {
        "container_cpu_usage_seconds_total",
        "container_memory_working_set_bytes",
    },
    "blackbox_exporter": {
        "probe_success",
        "probe_duration_seconds",
        "probe_ssl_earliest_cert_expiry",
        "probe_http_status_code",
    },
}


def all_exporter_metrics() -> set[str]:
    return set().union(*EXPORTER_METRICS.values())

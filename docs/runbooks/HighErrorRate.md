# HighErrorRate

**Severity:** critical

## What it means

More than 5% of requests to the demo app returned 5xx for 5 minutes.

## Alert expression (summary)

`job:http_request_error_ratio:rate5m{job="demo-app"}`

Source of truth: `prometheus/rules/`. Thresholds and `for` durations live there.

## Triage

1. Open Grafana, dashboard *Service RED*: which `route` and which `status` are failing (panel *Requests by status code*).
2. Check whether chaos is on: `curl localhost:8000/` shows `chaos_enabled`, and the *Chaos settings* panel shows the injected error rate. If you injected it on purpose, reset with `curl -X DELETE localhost:8000/chaos`.
3. Look at app logs: `docker compose logs --tail=200 app`.
4. Check dependencies and recent deploys (`demo_build_info` shows the running version).
5. Per route breakdown: `sum by (route) (rate(http_requests_total{status=~"5.."}[5m]))`.

## Mitigation

Roll back the last release, fix or disable the failing dependency, or scale out. Reset chaos if it is the cause.

## Resolution

Alert clears after the ratio is below 5% for the evaluation interval.

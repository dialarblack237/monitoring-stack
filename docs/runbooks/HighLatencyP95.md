# HighLatencyP95

**Severity:** warning

## What it means

p95 request latency stayed above 500 ms for 10 minutes.

## Alert expression (summary)

`job:http_request_duration_seconds:p95_5m{job="demo-app"}`

Source of truth: `prometheus/rules/`. Thresholds and `for` durations live there.

## Triage

1. Dashboard *Service RED*, panel *p95 latency by route*: one route or all?
2. Compare with *In-flight requests*: a growing gauge means requests are queueing.
3. Check host saturation on dashboard *Host* (CPU, memory) and container CPU (cAdvisor).
4. Check chaos latency: `demo_chaos_latency_milliseconds`; reset with `curl -X DELETE localhost:8000/chaos`.
5. Remember p95 comes from histogram buckets: precision is limited to bucket width (0.5s is a bucket edge on purpose).

## Mitigation

Remove the slow dependency or injected latency, add capacity, or optimise the slow route.

## Resolution

p95 is back under 0.5s.

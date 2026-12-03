# PromQL cheat sheet (queries used in this repo)

## Counters and rates
```promql
rate(http_requests_total[5m])                         # per-second rate, averaged over 5m
sum by (route) (rate(http_requests_total[5m]))        # aggregate, keep route
increase(http_requests_total[1h])                     # approx. count over 1h
```
Always `rate()` a counter before aggregating; never `rate(sum(...))`.

## Error ratio (RED: Errors)
```promql
sum(rate(http_requests_total{status=~"5.."}[5m]))
  /
sum(rate(http_requests_total[5m]))
```
Regex matchers are anchored: `5..` matches `500`..`599` only.

## Latency percentiles (RED: Duration)
```promql
histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket[5m])))
histogram_quantile(0.99, sum by (route, le) (rate(http_request_duration_seconds_bucket[5m])))
```
`le` must survive the aggregation. Result is an interpolation inside a bucket, so accuracy depends on bucket layout.
Average latency: `rate(..._sum[5m]) / rate(..._count[5m])`.

## Gauges
```promql
http_requests_in_progress
max_over_time(http_requests_in_progress[5m])
```

## Availability
```promql
up == 0                                   # failed scrapes
avg_over_time(up[1h])                     # fraction of successful scrapes
probe_success == 0                        # blackbox probe failed
(probe_ssl_earliest_cert_expiry - time()) / 86400   # days until cert expiry
```

## Host
```promql
1 - avg by (instance) (rate(node_cpu_seconds_total{mode="idle"}[5m]))              # CPU used
1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes                    # memory used
predict_linear(node_filesystem_avail_bytes{fstype!~"tmpfs|overlay"}[1h], 4*3600) < 0   # disk full in 4h
```

## Burn rate (see slo.md)
```promql
job:http_request_error_ratio:rate1h / 0.001           # burn rate against a 99.9% SLO
```

## Useful patterns
| Need | Pattern |
|---|---|
| Top 3 routes by traffic | `topk(3, sum by (route) (rate(http_requests_total[5m])))` |
| Compare with 1 day ago | `rate(http_requests_total[5m]) / rate(http_requests_total[5m] offset 1d)` |
| Return 0 instead of "no data" | `expr or vector(0)` |
| Join on matching labels | `a / on (instance) b` |
| Avoid divide-by-zero NaN | `a / clamp_min(b, 1e-9)` |

## Common mistakes
* Graphing a raw counter (always growing): use `rate`/`increase`.
* Range shorter than 4x the scrape interval: `rate(x[30s])` with 15s scrapes is unreliable.
* Averaging percentiles across instances: aggregate the *buckets*, then take the quantile.
* High-cardinality labels (user ids, raw URLs) in metrics.

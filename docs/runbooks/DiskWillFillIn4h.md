# DiskWillFillIn4h

**Severity:** warning

## What it means

`predict_linear` over the last hour says a filesystem runs out of space within 4 hours.

## Alert expression (summary)

`predict_linear(node_filesystem_avail_bytes{...}[1h], 4 * 3600) < 0`

Source of truth: `prometheus/rules/`. Thresholds and `for` durations live there.

## Triage

1. Find the mountpoint in the alert labels; check current free space on the *Host* dashboard.
2. `df -h` then `du -xh --max-depth=1 <mount> | sort -h | tail`.
3. Typical causes: runaway logs, Docker images/volumes (`docker system df`), Prometheus TSDB growth (retention is 7d here).
4. Linear extrapolation can false-positive on short bursts (a large temporary file); the 15m `for` filters most.

## Mitigation

Clean up, rotate logs, prune images, grow the volume, or shorten retention.

## Resolution

Free-space trend stops pointing below zero.

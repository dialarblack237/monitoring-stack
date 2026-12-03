# HighMemory

**Severity:** warning

## What it means

Memory utilisation (1 - MemAvailable/MemTotal) above 90% for 10 minutes.

## Alert expression (summary)

`instance:node_memory_utilisation:ratio`

Source of truth: `prometheus/rules/`. Thresholds and `for` durations live there.

## Triage

1. Dashboard *Host*, memory panel and container memory (working set) panel.
2. `docker stats --no-stream` for the biggest consumer; check for leaks (monotonic growth).
3. Check for OOM kills: `dmesg -T | grep -i oom` and `docker inspect <c> --format '{{.State.OOMKilled}}'`.
4. MemAvailable already counts reclaimable cache, so high values are real pressure.

## Mitigation

Restart the leaking process, set container memory limits, add RAM.

## Resolution

Utilisation under 90%.

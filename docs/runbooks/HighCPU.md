# HighCPU

**Severity:** warning

## What it means

Host CPU utilisation above 85% (5m average) for 10 minutes.

## Alert expression (summary)

`instance:node_cpu_utilisation:ratio_rate5m`

Source of truth: `prometheus/rules/`. Thresholds and `for` durations live there.

## Triage

1. Dashboard *Host*: CPU and load average; is it one host or all?
2. Container CPU panel (cAdvisor): which container dominates?
3. On the host: `top -o %CPU` or `docker stats`.
4. Correlate with request rate in *Service RED*: load spike or runaway process?

## Mitigation

Scale out, throttle/limit the noisy container (`cpus:` in compose), or fix the hot loop.

## Resolution

Utilisation under 85%.

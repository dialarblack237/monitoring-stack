# ErrorBudgetBurnFast

**Severity:** critical

## What it means

The 99.9% availability SLO is burning budget at 14.4x or more (1h and 5m windows both).

## Alert expression (summary)

`job:http_request_error_ratio:rate1h > 14.4 * 0.001 and job:http_request_error_ratio:rate5m > 14.4 * 0.001`

Source of truth: `prometheus/rules/`. Thresholds and `for` durations live there.

## Triage

1. This is an active, significant outage: 2% of the 30-day budget disappears every hour.
2. Follow the HighErrorRate runbook (same data, different framing).
3. Check how much budget is left: `1 - (job:http_request_error_ratio:rate3d / 0.001) * (3/30)` as a rough estimate, or the *Error budget burn rate* panel.

## Mitigation

Stop the bleeding first (rollback, failover), diagnose after.

## Resolution

Both windows drop below 1.44%. The 5m window makes it clear quickly.

# ErrorBudgetBurnSlow

**Severity:** critical

## What it means

The SLO is burning at 6x or more (6h and 30m windows): 5% of the budget in 6 hours.

## Alert expression (summary)

`job:http_request_error_ratio:rate6h > 6 * 0.001 and job:http_request_error_ratio:rate30m > 6 * 0.001`

Source of truth: `prometheus/rules/`. Thresholds and `for` durations live there.

## Triage

1. A smaller but sustained error source; at this rate the budget lasts 5 days.
2. Split errors by route and status: `sum by (route, status) (rate(http_requests_total{status=~"5.."}[30m]))`.
3. Look for a partial failure: one route, one dependency, one bad instance.

## Mitigation

Fix within hours; this is a page, not a ticket.

## Resolution

Both windows below 0.6%.

# ErrorBudgetBurnTicket

**Severity:** warning

## What it means

The SLO is burning at 1x or more (3d and 6h windows): the whole budget will be spent by period end.

## Alert expression (summary)

`job:http_request_error_ratio:rate3d > 1 * 0.001 and job:http_request_error_ratio:rate6h > 1 * 0.001`

Source of truth: `prometheus/rules/`. Thresholds and `for` durations live there.

## Triage

1. Slow leak of errors, often below any paging threshold.
2. Review the 3-day error trend and top failing routes; open a ticket with an owner.
3. Decide: fix the root cause, or renegotiate the SLO if it is unrealistic.

## Mitigation

Schedule the fix during working hours.

## Resolution

Both windows below 0.1%.

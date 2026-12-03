# SLO and multi-window, multi-burn-rate alerts

The demo service has one availability SLO: **99.9% of requests succeed (non-5xx) over a rolling 30 days**.
Implementation: `prometheus/rules/slo_recording.yml`, `prometheus/rules/slo_alerts.yml`;
arithmetic helper: `tools/slo_math.py` (unit-tested in `tests/test_slo_math.py`).
The approach follows the Google SRE Workbook, chapter "Alerting on SLOs".

## The maths

| Quantity | Formula | For 99.9% / 30d |
|---|---|---|
| Error budget | `1 - SLO` | `0.001` (0.1% of requests may fail) |
| Burn rate | `observed error ratio / error budget` | burn 1 = spending exactly the budget by period end |
| Budget consumed in a window | `burn * window / period` | `14.4 * 1h / 720h = 2%` |
| Time to exhaust the budget | `period / burn` | `720h / 14.4 = 50h` (about 2 days) |
| Alert threshold on error ratio | `burn * error budget` | `14.4 * 0.001 = 0.0144` (1.44%) |

Burn rate says *how fast* you are consuming budget, independent of the SLO target, which is why one
alert design works for every SLO. Choose the burn rate by deciding what fraction of the budget you
are willing to lose before someone is notified: `burn = fraction * period / window`.

## The three alerts

| Alert | Long window | Short window | Burn | Threshold | Budget spent in long window | Exhausted in | Action |
|---|---|---|---|---|---|---|---|
| `ErrorBudgetBurnFast` | 1h | 5m | 14.4x | 1.44% | 2% | 2 days | page (critical) |
| `ErrorBudgetBurnSlow` | 6h | 30m | 6x | 0.6% | 5% | 5 days | page (critical) |
| `ErrorBudgetBurnTicket` | 3d | 6h | 1x | 0.1% | 10% | 30 days | ticket (warning) |

Check: `14.4 * 1/720 = 0.02`, `6 * 6/720 = 0.05`, `1 * 72/720 = 0.10`.

## Why two windows

An alert on a single long window (say 1h at 14.4x) has a poor *reset time*: after the incident is fixed,
the 1h average stays above the threshold for tens of minutes, so the alert keeps paging for a problem
that no longer exists. Requiring a **short window** (1/12 of the long one) to *also* exceed the
threshold fixes that: once errors stop, the 5m window drops almost immediately and the alert resolves.
The **long window** keeps short blips (one bad minute) from paging anyone, because a blip cannot move
the 1h average above 14.4x.

```
fire  <=>  error_ratio[long]  > burn * budget   AND   error_ratio[short] > burn * budget
```

## Why these numbers

* 14.4x over 1h is the fastest of the classic tiers: it detects a total outage within minutes while only
  tolerating 2% of a month's budget.
* 6x over 6h catches slower, sustained failures that fast alerts miss.
* 1x over 3d catches slow leaks that would exhaust the budget exactly at period end; this is a ticket,
  nobody should be woken up for it.

## Worked example

Traffic 100 req/s, outage makes 5% of requests fail. Error ratio 0.05 means burn = `0.05 / 0.001 = 50`.
Both the 1h and 5m ratios exceed 1.44% after a few minutes, so `ErrorBudgetBurnFast` fires (after `for: 2m`).
Left alone, the 30-day budget is gone in `720 / 50 = 14.4` hours.
Now suppose only 0.8% fail: burn 8. That is below 14.4, but above 6, so `ErrorBudgetBurnSlow` fires once the
6h window catches up; budget lasts `720 / 8 = 90` hours.

## Recording rules and their limits

`job:http_request_error_ratio:rate{5m,30m,1h,6h,3d}` are recorded so the alert expressions stay cheap.
Notes: the ratio uses an `or ... * 0` arm so it is 0 rather than absent while no 5xx series exists; with
zero traffic the denominator is empty and the ratio is absent (no alert, which is a known blind spot:
pair the SLO alerts with `InstanceDown` and a blackbox probe). Counting only 5xx as failures is a
simplification; real SLOs should also consider latency (a latency SLI could use the 0.5s histogram bucket).
The 3d recording rule needs 3 days of data before it means anything.

## Alertmanager interaction

`ErrorBudgetBurnFast` inhibits `ErrorBudgetBurnSlow` and `ErrorBudgetBurnTicket` for the same `job`, so a major
outage produces one page rather than three.

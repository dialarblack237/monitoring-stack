"""Error-budget and burn-rate maths used by docs/slo.md and the alert rules.

Definitions (Google SRE Workbook, ch. 5 "Alerting on SLOs"):
  error budget      = 1 - SLO                       (e.g. 0.001 for 99.9%)
  burn rate         = observed error ratio / error budget
  budget consumed   = burn rate * window / SLO period
  time to exhaust   = SLO period / burn rate
"""
from __future__ import annotations

HOURS_PER_30D = 30 * 24  # 720


def error_budget(slo: float) -> float:
    if not 0.0 < slo < 1.0:
        raise ValueError("slo must be strictly between 0 and 1")
    return 1.0 - slo


def burn_rate(error_ratio: float, slo: float) -> float:
    if error_ratio < 0:
        raise ValueError("error_ratio must be >= 0")
    return error_ratio / error_budget(slo)


def error_ratio_threshold(burn: float, slo: float) -> float:
    """Error ratio at which the burn rate equals ``burn``."""
    return burn * error_budget(slo)


def budget_consumed(burn: float, window_hours: float, period_hours: float = HOURS_PER_30D) -> float:
    """Fraction of the whole period's error budget spent if ``burn`` holds for the window."""
    return burn * window_hours / period_hours


def burn_for_budget_fraction(fraction: float, window_hours: float, period_hours: float = HOURS_PER_30D) -> float:
    """Inverse of budget_consumed: the burn rate that spends ``fraction`` within the window."""
    return fraction * period_hours / window_hours


def hours_to_exhaustion(burn: float, period_hours: float = HOURS_PER_30D) -> float:
    if burn <= 0:
        return float("inf")
    return period_hours / burn


# (long window h, short window h, burn rate, severity): the table implemented in prometheus/rules/slo.yml
WINDOWS = [
    (1, 1 / 12, 14.4, "critical"),   # 1h + 5m,  2% of budget
    (6, 0.5, 6.0, "critical"),       # 6h + 30m, 5% of budget
    (72, 6, 1.0, "warning"),         # 3d + 6h, 10% of budget
]

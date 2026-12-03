"""Burn-rate helper vs the numbers documented in docs/slo.md (Google SRE Workbook table)."""
from __future__ import annotations

import math

import pytest

from tools import slo_math as m


def test_error_budget():
    assert m.error_budget(0.999) == pytest.approx(0.001)
    assert m.error_budget(0.99) == pytest.approx(0.01)


@pytest.mark.parametrize("bad", [0, 1, -0.5, 1.5])
def test_error_budget_rejects_invalid_slo(bad):
    with pytest.raises(ValueError):
        m.error_budget(bad)


def test_burn_rate_basic():
    assert m.burn_rate(0.001, 0.999) == pytest.approx(1.0)
    assert m.burn_rate(0.0144, 0.999) == pytest.approx(14.4)
    assert m.burn_rate(0.0, 0.999) == 0.0
    with pytest.raises(ValueError):
        m.burn_rate(-0.1, 0.999)


@pytest.mark.parametrize("burn,window_h,fraction", [(14.4, 1, 0.02), (6, 6, 0.05), (1, 72, 0.10)])
def test_documented_budget_consumption(burn, window_h, fraction):
    assert m.budget_consumed(burn, window_h) == pytest.approx(fraction)
    assert m.burn_for_budget_fraction(fraction, window_h) == pytest.approx(burn)


def test_documented_thresholds_for_999():
    assert m.error_ratio_threshold(14.4, 0.999) == pytest.approx(0.0144)
    assert m.error_ratio_threshold(6, 0.999) == pytest.approx(0.006)
    assert m.error_ratio_threshold(1, 0.999) == pytest.approx(0.001)


def test_time_to_exhaustion():
    assert m.hours_to_exhaustion(1) == 720
    assert m.hours_to_exhaustion(14.4) == pytest.approx(50.0)       # about 2 days
    assert m.hours_to_exhaustion(6) == pytest.approx(120.0)         # 5 days
    assert math.isinf(m.hours_to_exhaustion(0))


def test_windows_table_is_consistent_with_percentages():
    fractions = [m.budget_consumed(burn, long_h) for long_h, _, burn, _ in m.WINDOWS]
    assert fractions == pytest.approx([0.02, 0.05, 0.10])
    for long_h, short_h, _, _ in m.WINDOWS:
        assert short_h == pytest.approx(long_h / 12)   # short window is 1/12 of the long one


def test_burn_scales_with_slo():
    # same 1% errors burn 10x faster against a 99.9% SLO than against a 99% SLO
    assert m.burn_rate(0.01, 0.999) == pytest.approx(10 * m.burn_rate(0.01, 0.99))

"""Scoring thresholds, verdict rules and the trend maths."""
from datetime import date, timedelta

import pytest

from app import analytics, scoring

TODAY = date(2026, 12, 30)


@pytest.mark.parametrize("change,expected", [(-5.01, 1), (-5.0, 0), (0, 0), (5.0, 0), (5.01, -1), (None, None)])
def test_yield_thresholds(change, expected):
    assert scoring.score_yield(change, 5) == expected


def test_a_yield_move_of_exactly_five_points_is_not_a_signal():
    assert scoring.score_yield(analytics.change([(date(2026, 1, 5), 4.00), (date(2026, 1, 6), 4.05)], 1, "bp"), 5) == 0


@pytest.mark.parametrize("change,expected", [(-0.51, 1), (-0.5, 0), (0.5, 0), (0.51, -1), (None, None)])
def test_dollar_thresholds(change, expected):
    assert scoring.score_dxy(change, 0.5) == expected


def test_data_surprise_expires_after_five_days():
    assert scoring.score_surprise("Soft", TODAY - timedelta(days=5), TODAY, 5) == 1
    assert scoring.score_surprise("Soft", TODAY - timedelta(days=6), TODAY, 5) is None
    assert scoring.score_surprise("Hot", TODAY, TODAY, 5) == -1
    assert scoring.score_surprise("In line", TODAY, TODAY, 5) == 0
    assert scoring.score_surprise(None, None, TODAY, 5) is None


@pytest.mark.parametrize("rank,gld,expected", [
    (91, 5.0, -1), (50, -3.1, -1), (69, 0.1, 1), (69, 0.0, 0), (70, 2.0, 0), (90, -3.0, 0),
    (None, 1.0, None), (50, None, None)])
def test_flows_factor(config, rank, gld, expected):
    assert scoring.score_flows(rank, gld, config["scoring"]) == expected


def factors(*scores):
    return [{"name": f"f{i}", "score": s, "reason": "", "up": "u", "down": "d"} for i, s in enumerate(scores)]


def test_verdict_bands(config):
    rules = config["scoring"]
    assert scoring.verdict(factors(1, 1, 1, 0, 0), rules, None)["bias"] == "Buy bias"
    assert scoring.verdict(factors(-1, -1, -1, 0, 0), rules, None)["bias"] == "Sell bias"
    assert scoring.verdict(factors(1, 1, 0, 0, 0), rules, None)["bias"] == "Stand aside"


def test_missing_factor_marks_incomplete(config):
    result = scoring.verdict(factors(1, None, 1, 1, 0), config["scoring"], None)
    assert result["incomplete"] and result["missing"] == ["f1"] and result["total"] == 3


@pytest.mark.parametrize("minutes,wait", [(0, True), (120, True), (121, False), (-1, False), (None, False)])
def test_wait_before_a_high_impact_event(config, minutes, wait):
    assert scoring.verdict(factors(0, 0, 0, 0, 0), config["scoring"], minutes)["wait"] is wait


def bars(closes):
    return [(date(2026, 1, 1) + timedelta(days=i), c, c + 1, c - 1) for i, c in enumerate(closes)]


def test_adx_separates_trend_from_range():
    assert analytics.adx(bars([100 + 2 * i for i in range(60)])) > 60
    assert analytics.adx(bars([100 + (i % 2) * 2 for i in range(60)])) < 20
    assert analytics.adx(bars([100] * 10)) is None
    assert analytics.regime(26, 25, 20) == "Trending"
    assert analytics.regime(19, 25, 20) == "Ranging"
    assert analytics.regime(22, 25, 20) == "Unclear"
    assert analytics.regime(None, 25, 20) == "Unknown"


def test_range_break_uses_the_close():
    flat = bars([100] * 20)
    assert analytics.range_break(flat + [(date(2026, 2, 1), 101.5, 102, 100)])["direction"] == "up"
    assert analytics.range_break(flat + [(date(2026, 2, 1), 100.5, 105, 100)])["direction"] is None
    assert analytics.range_break(flat + [(date(2026, 2, 1), 98.0, 100, 97)])["direction"] == "down"
    assert analytics.range_break(flat) is None


def test_correlation_and_sign_flip():
    days = [date(2026, 1, 1) + timedelta(days=i) for i in range(30)]
    gold = [(d, 100 + (i % 3)) for i, d in enumerate(days)]
    mirror = [(d, 200 - (i % 3)) for i, d in enumerate(days)]
    assert analytics.correlation(gold, mirror, 20, "abs") < -0.99
    assert analytics.correlation(gold, mirror, 60, "abs") is None
    assert analytics.sign_flip(0.3, -0.4, 0.1)
    assert not analytics.sign_flip(0.05, -0.4, 0.1)
    assert not analytics.sign_flip(None, -0.4, 0.1)


def test_percentile_needs_a_full_year():
    assert analytics.percentile(list(range(52))) == 100
    assert analytics.percentile([5] * 51 + [1]) == pytest.approx(100 / 52)
    assert analytics.percentile(list(range(51))) is None

"""SVI and arbitrage tests."""

import numpy as np
import pandas as pd
import pytest

from vollab.arbitrage import calendar_gaps, density, quote_violations
from vollab.pricing import black76_price
from vollab.svi import SVI, fit_svi

K = np.linspace(-0.5, 0.3, 81)
GOOD = SVI(a=0.002, b=0.08, rho=-0.6, m=0.02, sigma=0.12)
# Gatheral and Jacquier (2014), credited to Axel Vogt: looks harmless but contains arbitrage.
VOGT = SVI(a=-0.0410, b=0.1331, rho=0.3060, m=0.3586, sigma=0.4153)
T = 0.25


def fit(curve, noise=0.0, half_spread=0.002):
    vol = curve.vol(K, T) + np.random.default_rng(0).normal(0, noise, K.size)
    return fit_svi(K, vol - half_spread, vol, vol + half_spread, T)


def test_formula_and_lowest_point():
    k_low = GOOD.m - GOOD.rho * GOOD.sigma / np.sqrt(1 - GOOD.rho**2)
    lowest = GOOD.a + GOOD.b * GOOD.sigma * np.sqrt(1 - GOOD.rho**2)
    assert GOOD.total_variance(k_low) == pytest.approx(lowest)
    assert GOOD.total_variance(K).min() >= lowest


def test_derivatives_match_finite_differences():
    h = 1e-4
    up, mid, down = (GOOD.total_variance(K + s) for s in (h, 0, -h))
    slope, curvature = GOOD.derivatives(K)
    np.testing.assert_allclose(slope, (up - down) / (2 * h), atol=1e-6)
    np.testing.assert_allclose(curvature, (up - 2 * mid + down) / h**2, atol=1e-5)


def test_exact_smile_is_recovered():
    result = fit(GOOD)
    for name in ("a", "b", "rho", "m", "sigma"):
        assert getattr(result.curve, name) == pytest.approx(getattr(GOOD, name), abs=1e-4)
    assert result.rmse < 1e-6
    assert result.inside_spread == 1


def test_noisy_smile_is_recovered_within_the_noise():
    result = fit(GOOD, noise=0.001)
    np.testing.assert_allclose(result.curve.vol(K, T), GOOD.vol(K, T), atol=0.001)
    assert result.rmse == pytest.approx(0.001, rel=0.3)
    assert result.converged


def test_fit_respects_its_limits_on_strange_data():
    vol = np.random.default_rng(1).uniform(0.05, 0.9, K.size)
    curve = fit_svi(K, vol - 0.01, vol, vol + 0.01, T).curve
    assert curve.b >= 0
    assert abs(curve.rho) < 1
    assert curve.sigma > 0
    assert curve.a + curve.b * curve.sigma * np.sqrt(1 - curve.rho**2) >= -1e-12
    assert curve.b * (1 + abs(curve.rho)) <= 2 + 1e-12


def test_fit_needs_at_least_five_points():
    with pytest.raises(ValueError):
        fit_svi(K[:4], K[:4], K[:4], K[:4], T)


def test_good_curve_has_no_butterfly_arbitrage():
    grid = np.linspace(-1.5, 1.5, 3001)
    assert GOOD.g(grid).min() >= 0


def test_vogt_curve_has_butterfly_arbitrage():
    grid = np.linspace(-1.5, 1.5, 3001)
    assert VOGT.total_variance(grid).min() > 0
    assert VOGT.g(grid).min() < 0


def test_density_is_a_probability_distribution():
    grid = np.linspace(-6, 4, 200_001)
    p = density(GOOD, grid)
    assert np.trapezoid(p, grid) == pytest.approx(1, abs=1e-3)
    assert np.trapezoid(p * np.exp(grid), grid) == pytest.approx(1, abs=1e-3)


def test_calendar_check():
    higher = SVI(GOOD.a + 0.01, GOOD.b, GOOD.rho, GOOD.m, GOOD.sigma)
    assert calendar_gaps(GOOD, higher, K).min() == pytest.approx(0.01)
    crossing = SVI(GOOD.a + 0.001, 0.04, GOOD.rho, GOOD.m, GOOD.sigma)
    assert calendar_gaps(GOOD, crossing, K).min() < 0


def make_quotes():
    strikes = np.arange(80.0, 121.0, 5)
    is_call = strikes >= 100
    mid = black76_price(100, strikes, 0.5, 0.2, 1, is_call)
    return pd.DataFrame(
        {
            "strike": strikes,
            "opt_type": np.where(is_call, "C", "P"),
            "bid": mid - 0.02,
            "ask": mid + 0.02,
        }
    )


def test_fair_quotes_have_no_violations():
    assert quote_violations(make_quotes()) == {"order": 0, "convexity": 0}


def test_bad_quotes_are_counted():
    quotes = make_quotes()
    quotes.loc[quotes["strike"] == 110, ["bid", "ask"]] += 5
    found = quote_violations(quotes)
    assert found["order"] >= 1
    assert found["convexity"] >= 1


def test_optional_repair_removes_butterfly_arbitrage():
    k = np.linspace(-0.6, 0.6, 81)
    vol = VOGT.vol(k, 1)
    plain, repaired = (
        fit_svi(k, vol - 0.002, vol, vol + 0.002, 1, repair=choice).curve
        for choice in (False, True)
    )
    grid = np.linspace(-1.5, 1.5, 3001)
    assert plain.g(grid).min() < 0
    assert repaired.g(grid).min() >= 0

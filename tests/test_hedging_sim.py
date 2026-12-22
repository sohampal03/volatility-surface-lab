"""Prove the hedging engine on simulated prices, where the right answer is known."""

import numpy as np
import pytest

from vollab.attribution import attribute, gamma_theta_edge
from vollab.hedging import hedge_short_straddle, simulate_prices

DAY = 1 / 252
MONTH = 21
PATHS = 20_000


def run(implied, realised, steps=MONTH, r=0.0, q=0.0, seed=7, **options):
    """Sell a one-month straddle on many simulated paths."""
    dt = MONTH * DAY / steps
    spot = simulate_prices(100, realised, r - q, dt, steps, PATHS, np.random.default_rng(seed))
    return hedge_short_straddle(spot, np.full_like(spot, implied), r, q, dt, **options)


def error_of_mean(values):
    return values.std() / np.sqrt(values.size)


def test_simulated_prices_have_the_right_vol_and_drift():
    spot = simulate_prices(100, 0.2, 0.03, DAY, 252, PATHS, np.random.default_rng(1))
    returns = np.diff(np.log(spot), axis=1)
    assert returns.std() * np.sqrt(252) == pytest.approx(0.2, rel=0.01)
    assert spot[:, -1].mean() == pytest.approx(100 * np.exp(0.03), rel=0.01)


def test_daily_pnl_adds_up_to_the_final_account():
    """The daily numbers must equal the money left after closing everything."""
    book = run(0.25, 0.2, r=0.04, q=0.015, hedge_cost=0.0002, option_half_spread=0.01)
    np.testing.assert_allclose(book.pnl.sum(axis=1), book.final_account, atol=1e-9)


def test_components_plus_residual_equal_the_total():
    book = run(0.25, 0.2, r=0.04, q=0.015, hedge_cost=0.0002, option_half_spread=0.01)
    np.testing.assert_allclose(sum(attribute(book).values()), book.pnl, atol=1e-10)


def test_signs_for_a_short_straddle():
    parts = attribute(run(0.2, 0.2))
    assert (parts["gamma"] <= 0).all()
    assert (parts["theta"] >= 0).all()
    np.testing.assert_allclose(parts["delta"], 0, atol=1e-12)
    np.testing.assert_allclose(parts["vega"], 0, atol=1e-12)


def test_a_rise_in_implied_vol_hurts_a_short_straddle():
    spot, implied = np.full((1, MONTH + 1), 100.0), np.full((1, MONTH + 1), 0.25)
    implied[0, 0] = 0.20
    book = hedge_short_straddle(spot, implied, 0, 0, DAY)
    assert attribute(book)["vega"][0, 0] < 0
    assert book.pnl[0, 0] < 0


@pytest.mark.parametrize(("implied", "realised"), [(0.25, 0.15), (0.20, 0.30)])
def test_average_pnl_matches_the_gamma_theta_formula(implied, realised):
    book = run(implied, realised, r=0.04, q=0.015)
    total = book.pnl.sum(axis=1)
    edge = gamma_theta_edge(book, realised).sum(axis=1)
    assert total.mean() == pytest.approx(edge.mean(), rel=0.03)
    assert np.sign(total.mean()) == np.sign(implied - realised)


def test_no_edge_when_implied_equals_realised():
    total = run(0.2, 0.2).pnl.sum(axis=1)
    assert abs(total.mean()) < 3 * error_of_mean(total)


def test_hedging_more_often_reduces_the_risk():
    spreads = [run(0.2, 0.2, steps=steps).pnl.sum(axis=1).std() for steps in (21, 84, 336)]
    # Four times as many hedges should roughly halve the spread of results.
    assert spreads[1] / spreads[0] == pytest.approx(0.5, abs=0.06)
    assert spreads[2] / spreads[1] == pytest.approx(0.5, abs=0.06)


def test_weekly_and_band_hedging_trade_less_and_risk_more():
    daily = run(0.2, 0.2, hedge_cost=0.001)
    weekly = run(0.2, 0.2, hedge_cost=0.001, every=5)
    band = run(0.2, 0.2, hedge_cost=0.001, band=0.15)
    for other in (weekly, band):
        assert other.costs.sum() < daily.costs.sum()
        assert other.pnl.sum(axis=1).std() > daily.pnl.sum(axis=1).std()
    assert np.abs(attribute(weekly)["delta"]).max() > 0


def test_gap_to_the_formula_vanishes_as_steps_get_shorter():
    """The formula is for continuous time, so four times more steps should quarter the gap."""
    gaps = []
    for steps in (21, 84, 336):
        book = run(0.20, 0.05, steps=steps)
        gaps.append(book.pnl.sum(axis=1).mean() - gamma_theta_edge(book, 0.05).sum(axis=1).mean())
    assert gaps[1] / gaps[0] == pytest.approx(0.25, abs=0.08)
    assert gaps[2] / gaps[1] == pytest.approx(0.25, abs=0.08)

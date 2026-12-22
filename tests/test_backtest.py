"""Backtest tests on made-up history."""

import numpy as np
import pandas as pd
import pytest

from vollab.backtest import bill_to_continuous, break_even_multiplier, performance, run_backtest

SETTINGS = {
    "days": 21,
    "vix_multiplier": 1.0,
    "dividend_yield": 0.0,
    "hedge_cost": 0.0,
    "option_half_spread": 0.0,
}


@pytest.fixture
def market():
    dates = pd.bdate_range("2020-01-01", periods=110)
    returns = np.random.default_rng(0).normal(0, 0.10 / np.sqrt(252), 110)
    index = pd.DataFrame({"date": dates, "close": 1000 * np.exp(np.cumsum(returns))})
    vix = pd.DataFrame({"date": dates, "close": 20.0})
    bills = pd.DataFrame({"date": dates[::5], "value": 4.0})
    return index, vix, bills


def test_bill_discount_rate_is_converted():
    # A 4% discount rate prices a 91-day bill at 1 - 0.04 x 91 / 360.
    price = 1 - 0.04 * 91 / 360
    assert bill_to_continuous(4.0) == pytest.approx(-np.log(price) * 365 / 91)
    assert bill_to_continuous(0.0) == 0


def test_trades_follow_each_other_without_overlap(market):
    result = run_backtest(*market, SETTINGS)
    assert len(result.trades) == 5
    trades = result.trades
    assert (trades["start"].to_numpy()[1:] == trades["end"].to_numpy()[:-1]).all()


def test_selling_20_vol_in_a_10_vol_market_makes_money(market):
    result = run_backtest(*market, SETTINGS)
    assert (result.trades["pnl"] > 0).all()
    parts = result.trades[list(result.parts)]
    np.testing.assert_allclose(parts.sum(axis=1), result.trades["pnl"], atol=1e-10)


def test_lower_implied_vol_and_costs_reduce_profit(market):
    base = run_backtest(*market, SETTINGS).trades["pnl"].mean()
    cheaper = run_backtest(*market, SETTINGS | {"vix_multiplier": 0.8}).trades["pnl"].mean()
    costly = run_backtest(*market, SETTINGS | {"hedge_cost": 0.001}).trades["pnl"].mean()
    assert cheaper < base
    assert costly < base


def test_future_rates_are_never_used(market):
    index, vix, bills = market
    changed = bills.assign(value=np.where(bills["date"] > index["date"].iloc[0], 9.0, 4.0))
    first = [run_backtest(index, vix, b, SETTINGS).trades["pnl"].iloc[0] for b in (bills, changed)]
    assert first[0] == first[1]


def test_performance_statistics():
    stats = performance(pd.Series([0.01, 0.02, -0.05, 0.01]), trades_per_year=12)
    assert stats["mean"] == pytest.approx(-0.0025)
    assert stats["hit_rate"] == 0.75
    assert stats["worst"] == -0.05
    assert stats["max_drawdown"] == pytest.approx(-0.05)
    assert stats["sharpe"] < 0
    assert performance(pd.Series([-0.03, 0.01]), 12)["max_drawdown"] == pytest.approx(-0.03)


def test_break_even_is_near_the_true_vol(market):
    """The index really moves at about 10 vol and VIX says 20, so break-even is about one half."""
    index, vix, bills = market
    multiplier = break_even_multiplier(index, vix, bills, SETTINGS)
    returns = np.log(index["close"]).diff().dropna()
    assert multiplier == pytest.approx(returns.std() * np.sqrt(252) / 0.20, abs=0.05)
    average = run_backtest(index, vix, bills, SETTINGS | {"vix_multiplier": multiplier})
    assert average.trades["pnl"].mean() == pytest.approx(0, abs=1e-5)

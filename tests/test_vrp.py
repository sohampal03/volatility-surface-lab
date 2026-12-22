"""Realised volatility and risk premium tests."""

import numpy as np
import pandas as pd
import pytest

from vollab.realized import following_realized_vol
from vollab.vrp import premium_table, separate_windows, summarise, worst_in_period

WINDOW = 21


def make_daily(values, name):
    dates = pd.bdate_range("2020-01-01", periods=len(values))
    return pd.DataFrame({"underlying": name, "date": dates, "close": values})


@pytest.fixture
def index():
    """An index that moves exactly 1% up or down every day, so its vol is known."""
    moves = np.where(np.arange(200) % 2 == 0, 0.01, -0.01)
    return make_daily(100 * np.exp(np.cumsum(moves)), "^GSPC")


def test_known_realised_vol(index):
    vol = following_realized_vol(index["close"], WINDOW)
    np.testing.assert_allclose(vol.iloc[:-WINDOW], 0.01 * np.sqrt(252))
    assert vol.iloc[-WINDOW:].isna().all()


def test_only_the_following_days_are_used():
    """A crash on day 50 must count for day 49 (the day before) but not for day 50 itself."""
    close = np.full(100, 100.0)
    close[50:] = 80
    vol = following_realized_vol(pd.Series(close), WINDOW)
    assert vol[49] == pytest.approx(np.sqrt(252 / WINDOW) * np.log(1 / 0.8))
    assert vol[50] == 0
    assert vol[50 - WINDOW] > 0
    assert vol[50 - WINDOW - 1] == 0


def test_premium_is_vix_minus_what_followed(index):
    table = premium_table(make_daily(np.full(200, 20.0), "^VIX"), index, WINDOW)
    realised = 0.01 * np.sqrt(252)
    assert len(table) == 200 - WINDOW
    np.testing.assert_allclose(table["premium"], 0.20 - realised)
    np.testing.assert_allclose(table["variance_premium"], 0.04 - realised**2)
    assert table["end"].iloc[0] == index["date"].iloc[WINDOW]


def test_separate_windows_never_overlap(index):
    table = premium_table(make_daily(np.full(200, 20.0), "^VIX"), index, WINDOW)
    separate = separate_windows(table, WINDOW)
    assert len(separate) == 9
    assert (separate["date"].to_numpy()[1:] >= separate["end"].to_numpy()[:-1]).all()


def test_missing_vix_days_do_not_create_overlap(index):
    vix = make_daily(np.full(200, 20.0), "^VIX").drop(index=[3, 40, 41])
    separate = separate_windows(premium_table(vix, index, WINDOW), WINDOW)
    assert (separate["date"].to_numpy()[1:] >= separate["end"].to_numpy()[:-1]).all()


def test_summary_and_worst():
    table = pd.DataFrame(
        {
            "date": pd.date_range("2020-01-01", periods=4),
            "premium": [0.04, 0.02, -0.10, 0.04],
        }
    )
    stats = summarise(table["premium"])
    assert stats["count"] == 4
    assert stats["mean"] == pytest.approx(0)
    assert stats["median"] == pytest.approx(0.03)
    assert stats["share_positive"] == pytest.approx(0.75)
    assert stats["skewness"] < 0
    assert stats["standard_error"] == pytest.approx(table["premium"].std() / 2)
    assert worst_in_period(table, "2020-01-01", "2020-01-31")["premium"] == -0.10
    assert worst_in_period(table, "1999-01-01", "1999-12-31") is None

"""Cleaning, forward and smile tests, on a made-up market where the answers are known."""

from datetime import UTC, datetime

import numpy as np
import pandas as pd
import pytest

from vollab.clean import usable_quotes, years_to_expiry
from vollab.config import load_config
from vollab.forward import fit_forward, fit_forwards, treasury_rate
from vollab.pricing import black76_price
from vollab.smile import analyse, smile_points

CONFIG = load_config()
QUOTE_TS = pd.Timestamp(datetime(2027, 1, 4, 20, tzinfo=UTC))
FORWARD, RATE = 102.0, 0.04
TREASURIES = {"DGS1MO": 4.0, "DGS3MO": 4.0, "DGS6MO": 4.0, "DGS1": 4.0, "DGS2": 4.0}


def true_vol(strike):
    """A made-up smile that slopes down, like an equity index."""
    return 0.2 - 0.3 * np.log(strike / FORWARD)


@pytest.fixture
def market():
    """One expiry with calls and puts at every strike, and a bid-ask spread of 0.02."""
    strikes = np.arange(80.0, 121.0)
    expiry = pd.Timestamp("2027-07-02")
    rows = pd.concat(
        [pd.DataFrame({"strike": strikes, "opt_type": t}) for t in "CP"], ignore_index=True
    )
    rows["root"], rows["expiry"] = "SPXW", expiry
    rows["T"] = years_to_expiry(rows, QUOTE_TS)
    is_call = rows["opt_type"] == "C"
    df = np.exp(-RATE * rows["T"])
    mid = black76_price(FORWARD, rows["strike"], rows["T"], true_vol(rows["strike"]), df, is_call)
    rows["bid"], rows["ask"] = mid - 0.01, mid + 0.01
    rows["last_trade_ts"], rows["yahoo_iv"] = QUOTE_TS, 0.5
    return rows.drop(columns="T")


def test_years_to_expiry_uses_the_settlement_time():
    rows = pd.DataFrame({"root": ["SPX", "SPXW"], "expiry": [pd.Timestamp("2027-01-15")] * 2})
    years = years_to_expiry(rows, QUOTE_TS)
    assert years[0] * 365 == pytest.approx(10 + 18.5 / 24)
    assert (years[1] - years[0]) * 365 * 24 == pytest.approx(6.5)


def test_each_filter_is_counted(market):
    market.loc[0, "bid"] = 0
    market.loc[1, "ask"] = market.loc[1, "bid"]
    market.loc[2, ["bid", "ask"]] = [0.01, 0.02]
    market.loc[3, "last_trade_ts"] = QUOTE_TS - pd.Timedelta(days=60)
    kept, removed = usable_quotes(market, QUOTE_TS, CONFIG["cleaning"])
    assert list(removed.values()) == [1, 1, 1, 1]
    assert len(kept) == len(market) - 4


def test_forward_and_discount_factor_are_recovered(market):
    quotes, _ = usable_quotes(market, QUOTE_TS, CONFIG["cleaning"])
    fit = fit_forward(quotes, CONFIG["forward"], TREASURIES)
    assert fit["F"] == pytest.approx(FORWARD, abs=1e-6)
    assert fit["DF"] == pytest.approx(np.exp(-RATE * fit["T"]), abs=1e-6)
    assert fit["rate"] == pytest.approx(RATE, abs=1e-5)
    assert fit["r_squared"] == pytest.approx(1)
    assert fit["note"] == ""


def test_large_rate_gap_is_flagged(market):
    quotes, _ = usable_quotes(market, QUOTE_TS, CONFIG["cleaning"])
    fit = fit_forward(quotes, CONFIG["forward"], dict.fromkeys(TREASURIES, 1.0))
    assert "Treasury" in fit["note"]


def test_quote_that_breaks_parity_is_flagged(market):
    broken = (market["strike"] == 101) & (market["opt_type"] == "C")
    market.loc[broken, ["bid", "ask"]] += 1
    quotes, _ = usable_quotes(market, QUOTE_TS, CONFIG["cleaning"])
    assert "parity" in fit_forward(quotes, CONFIG["forward"], TREASURIES)["note"]


def test_expiry_with_too_few_pairs_is_reported_not_hidden(market):
    few = market[(market["opt_type"] == "C") | (market["strike"] < 82)]
    quotes, _ = usable_quotes(few, QUOTE_TS, CONFIG["cleaning"])
    fits = fit_forwards(quotes, CONFIG["forward"], TREASURIES)
    assert len(fits) == 1
    assert np.isnan(fits.loc[0, "F"])
    assert "pairs" in fits.loc[0, "note"]
    assert smile_points(quotes, fits, CONFIG["cleaning"])[0].empty


def test_treasury_yield_is_converted_and_interpolated():
    rates = {"DGS1MO": 4.0, "DGS3MO": 4.0, "DGS6MO": 4.0, "DGS1": 5.0}
    assert treasury_rate(0.25, rates) == pytest.approx(2 * np.log(1.02))
    assert treasury_rate(0.25, rates) < treasury_rate(0.75, rates) < treasury_rate(1, rates)
    assert np.isnan(treasury_rate(0.25, {}))


def test_smile_recovers_the_true_vols_from_otm_options_only(market):
    quotes, _ = usable_quotes(market, QUOTE_TS, CONFIG["cleaning"])
    fits = fit_forwards(quotes, CONFIG["forward"], TREASURIES)
    points, removed = smile_points(quotes, fits, CONFIG["cleaning"])
    np.testing.assert_allclose(points["iv_mid"], true_vol(points["strike"]), atol=1e-5)
    assert (points["iv_bid"] < points["iv_mid"]).all()
    assert (points["iv_mid"] < points["iv_ask"]).all()
    assert ((points["opt_type"] == "C") == (points["strike"] >= FORWARD)).all()
    assert points["strike"].is_unique
    assert removed["In the money (the other side is used)"] == 41


def test_wide_spreads_are_dropped_from_the_smile(market):
    wide = (market["strike"] == 90) & (market["opt_type"] == "P")
    mid = market.loc[wide, ["bid", "ask"]].mean(axis=1)
    market.loc[wide, "bid"], market.loc[wide, "ask"] = mid * 0.5, mid * 1.5
    quotes, _ = usable_quotes(market, QUOTE_TS, CONFIG["cleaning"])
    fits = fit_forwards(quotes, CONFIG["forward"], TREASURIES)
    points, _ = smile_points(quotes, fits, CONFIG["cleaning"])
    assert 90 not in points["strike"].to_list()


def test_the_whole_chain_accounts_for_every_quote(market):
    result = analyse(market, QUOTE_TS, TREASURIES, CONFIG)
    assert len(result.points) == 41
    assert len(result.points) + sum(result.removed.values()) == len(market)


def test_no_usable_quotes_gives_an_empty_result_not_an_error(market):
    result = analyse(market.assign(bid=0.0), QUOTE_TS, TREASURIES, CONFIG)
    assert result.forwards.empty
    assert result.points.empty


def test_an_expiry_with_only_calls_has_no_forward(market):
    calls = market[market["opt_type"] == "C"]
    result = analyse(calls, QUOTE_TS, TREASURIES, CONFIG)
    assert result.forwards.loc[0, "note"] == "No call-put pairs"
    assert result.points.empty

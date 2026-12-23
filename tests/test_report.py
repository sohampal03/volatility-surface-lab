"""Run the whole report on a small made-up market, saved in a temporary database."""

from datetime import UTC, datetime

import numpy as np
import pandas as pd
import pytest

from vollab.config import load_config
from vollab.data import storage, yahoo
from vollab.pricing import black76_price
from vollab.report import build_report, gamma_theta_proof
from vollab.svi import SVI

QUOTE_TS = datetime(2027, 1, 4, 21, tzinfo=UTC)
CURVES = {
    datetime(2027, 1, 22): SVI(0.0005, 0.02, -0.5, 0.02, 0.05),
    datetime(2027, 3, 26): SVI(0.004, 0.03, -0.5, 0.02, 0.08),
}


def make_options():
    tables = []
    for expiry, curve in CURVES.items():
        T = (yahoo.expiry_time("SPXW", expiry) - QUOTE_TS).total_seconds() / 86400 / 365
        k = np.linspace(-0.15, 0.08, 47)
        for option_type in "CP":
            mid = black76_price(100, 100 * np.exp(k), T, curve.vol(k, T), 0.99, option_type == "C")
            tables.append(
                pd.DataFrame(
                    {
                        "contract_symbol": [f"{option_type}{i}" for i in range(47)],
                        "root": "SPXW",
                        "expiry": expiry.date(),
                        "opt_type": option_type,
                        "strike": 100 * np.exp(k),
                        "bid": mid * 0.99,
                        "ask": mid * 1.01,
                        "last_trade_ts": pd.Timestamp(QUOTE_TS),
                    }
                )
            )
    return pd.concat(tables, ignore_index=True)


@pytest.fixture
def config(tmp_path):
    config = load_config() | {"database": tmp_path / "t.duckdb"}
    dates = pd.bdate_range(end="2027-01-04", periods=300).date
    closes = 100 * np.exp(np.cumsum(np.random.default_rng(3).normal(0, 0.008, 300)))
    with storage.connect(config["database"]) as db:
        snapshot = yahoo.Snapshot(
            QUOTE_TS, "^SPX", 100, QUOTE_TS, "REGULAR", make_options(), vix=17.0
        )
        storage.save_snapshot(db, snapshot)
        for ticker, values in (("^GSPC", closes), ("^VIX", np.full(300, 17.0))):
            rows = pd.DataFrame({"underlying": ticker, "date": dates, "close": values})
            storage.save_history(db, "underlying_daily", rows)
        rates = pd.DataFrame({"date": dates, "series": "DTB3", "value": 4.0})
        storage.save_history(db, "rates_daily", rates)
    return config


def test_report_and_every_figure(config):
    plots = pytest.importorskip("vollab.plots")
    report = build_report(config)
    assert len(report.slices) == 2
    assert 0 < report.atm_30 < report.whole_smile_30 < 1
    assert report.atm_to_vix == pytest.approx(report.atm_30 / 0.17)
    assert report.premium["count"] == len(report.months) == len(report.backtest.trades)
    assert report.by_multiplier["mean"].is_monotonic_increasing
    for draw in plots.FIGURES.values():
        figure = draw(report)
        assert figure.axes
        plots.plt.close(figure)


def test_report_needs_saved_data(tmp_path):
    with pytest.raises(RuntimeError, match="Launch the website"):
        build_report(load_config() | {"database": tmp_path / "empty.duckdb"})


def test_proof_table_follows_the_formula():
    table = gamma_theta_proof(paths=4000)
    # Daily steps leave a gap of a few percent. test_hedging_sim.py shows that it vanishes.
    np.testing.assert_allclose(table["simulated"], table["formula"], rtol=0.06, atol=0.05)
    equal = table[np.isclose(table["realised"], 0.20)].iloc[0]
    assert equal["formula"] == pytest.approx(0, abs=1e-9)

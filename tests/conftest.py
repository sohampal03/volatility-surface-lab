"""A small made-up market in a temporary database, shared by the report and website tests."""

from datetime import UTC, datetime

import numpy as np
import pandas as pd
import pytest

from vollab.config import load_config
from vollab.data import storage, yahoo
from vollab.pricing import black76_price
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

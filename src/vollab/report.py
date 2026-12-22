"""Compute everything the README, the notebook and the figures show, from saved data only."""

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from vollab.attribution import gamma_theta_edge
from vollab.backtest import Backtest, break_even_multiplier, performance, run_backtest
from vollab.data.launch import LaunchData, read_saved
from vollab.hedging import hedge_short_straddle, simulate_prices
from vollab.metrics import constant_maturity_vol
from vollab.realized import TRADING_DAYS
from vollab.smile import Analysis, analyse
from vollab.surface import (
    Slice,
    at_the_money_to_vix,
    fit_surface,
    measures_report,
    one_per_date,
    whole_smile_vols,
)
from vollab.vrp import premium_table, separate_windows, summarise


@dataclass(frozen=True)
class Report:
    """All results of one run. Vols and P&L are decimals."""

    data: LaunchData
    analysis: Analysis
    all_slices: list[Slice]
    slices: list[Slice]
    measures: pd.DataFrame
    atm_30: float
    whole_smile_30: float
    atm_to_vix: float
    months: pd.DataFrame
    premium: dict[str, float]
    proof: pd.DataFrame
    backtest: Backtest
    results: dict[str, float]
    by_multiplier: pd.DataFrame
    break_even: float


def gamma_theta_proof(
    implied: float = 0.20, paths: int = 10_000, days: int = 21, seed: int = 42
) -> pd.DataFrame:
    """Compare simulated hedged P&L with 1/2 gamma S^2 (implied^2 - realised^2) dt.

    One row per realised vol. P&L is for an index at 100.
    """
    dt = 1 / TRADING_DAYS
    rows = []
    for realised in np.arange(0.05, 0.41, 0.05):
        rng = np.random.default_rng(seed)
        spot = simulate_prices(100, realised, 0, dt, days, paths, rng)
        book = hedge_short_straddle(spot, np.full_like(spot, implied), 0, 0, dt)
        total = book.pnl.sum(axis=1)
        rows.append(
            {
                "realised": realised,
                "simulated": total.mean(),
                "spread": total.std(),
                "formula": gamma_theta_edge(book, realised).sum(axis=1).mean(),
            }
        )
    return pd.DataFrame(rows)


def build_report(config: dict[str, Any]) -> Report:
    """Run the full project on the data saved at the last website launch.

    Raises
    ------
    RuntimeError
        If the website has never been launched, so nothing is saved yet.
    """
    data = read_saved(config)
    vix, index = data.history["^VIX"], data.history["^GSPC"]
    if data.snapshot is None or vix.empty or index.empty or data.bill_rate.empty:
        raise RuntimeError("No saved data. Launch the website once, then try again.")

    analysis = analyse(data.options, data.snapshot["quote_ts"], data.yields, config)
    all_slices, _ = fit_surface(analysis.points, config["svi"])
    slices = one_per_date(all_slices)
    measures = measures_report(slices)

    window = config["risk_premium"]["window"]
    months = separate_windows(premium_table(vix, index, window), window)

    settings, market = config["backtest"], (index, vix, data.bill_rate)
    per_year = TRADING_DAYS / settings["days"]
    backtest = run_backtest(*market, settings)
    rows = []
    for multiplier in np.arange(0.70, 1.001, 0.05):
        trades = run_backtest(*market, settings | {"vix_multiplier": multiplier}).trades
        rows.append({"multiplier": multiplier} | performance(trades["pnl"], per_year))

    return Report(
        data=data,
        analysis=analysis,
        all_slices=all_slices,
        slices=slices,
        measures=measures,
        atm_30=constant_maturity_vol(30, measures["T"], measures["atm_vol"]),
        whole_smile_30=constant_maturity_vol(
            30, measures["T"], whole_smile_vols(slices, analysis.points)
        ),
        atm_to_vix=at_the_money_to_vix(measures, vix, data.snapshot["quote_ts"]),
        months=months,
        premium=summarise(months["premium"]),
        proof=gamma_theta_proof(),
        backtest=backtest,
        results=performance(backtest.trades["pnl"], per_year),
        by_multiplier=pd.DataFrame(rows),
        break_even=break_even_multiplier(*market, settings),
    )

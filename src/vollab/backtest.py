"""Sell a hedged one-month S&P 500 straddle every month, using VIX as the implied vol."""

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from numpy.typing import ArrayLike
from scipy.optimize import brentq

from vollab.attribution import attribute
from vollab.hedging import HedgedBook, hedge_short_straddle
from vollab.realized import TRADING_DAYS

BILL_DAYS = 91


@dataclass(frozen=True)
class Backtest:
    """``trades`` has one row per straddle. All P&L is a fraction of the index at the start.

    ``parts`` holds the daily P&L split, one row per trade and one column per day.
    """

    trades: pd.DataFrame
    parts: dict[str, np.ndarray]
    book: HedgedBook


def bill_to_continuous(percent: ArrayLike) -> np.ndarray:
    """Turn a Treasury bill discount rate into a continuously compounded rate (Hull chapter 6).

    A bill quoted at d costs P = 1 - d x 91 / 360 per 1 of face value, so r = -ln(P) x 365 / 91.
    """
    price = 1 - np.asarray(percent) / 100 * BILL_DAYS / 360
    return -np.log(price) * 365 / BILL_DAYS


def run_backtest(
    index: pd.DataFrame,
    vix: pd.DataFrame,
    bills: pd.DataFrame,
    settings: dict[str, Any],
    every: int = 1,
    band: float | None = None,
) -> Backtest:
    """Run back-to-back one-month trades over the whole history.

    Each straddle is struck at the forward, priced with BSM at vol = VIX x ``vix_multiplier``,
    marked every day with that day's VIX, and held to expiry. The interest rate is the last one
    known on the day of the sale.
    """
    days = settings["days"]
    market = index[["date", "close"]].merge(vix[["date", "close"]], on="date", suffixes=("", "_v"))
    market = pd.merge_asof(market, bills, on="date").dropna(ignore_index=True)

    starts = np.arange(0, len(market) - days, days)
    rows = starts[:, None] + np.arange(days + 1)
    spot = market["close"].to_numpy()[rows]
    book = hedge_short_straddle(
        spot=spot,
        implied=market["close_v"].to_numpy()[rows] / 100 * settings["vix_multiplier"],
        r=bill_to_continuous(market["value"].to_numpy()[starts]),
        q=settings["dividend_yield"],
        dt=1 / TRADING_DAYS,
        every=every,
        band=band,
        hedge_cost=settings["hedge_cost"],
        option_half_spread=settings["option_half_spread"],
    )
    scale = spot[:, [0]]
    parts = {name: value / scale for name, value in attribute(book).items()}
    dates = market["date"].to_numpy()
    trades = pd.DataFrame(
        {
            "start": dates[starts],
            "end": dates[starts + days],
            "implied": book.implied[:, 0],
            "premium": book.straddle[:, 0] / scale[:, 0],
            "pnl": (book.pnl / scale).sum(axis=1),
        }
        | {name: value.sum(axis=1) for name, value in parts.items()}
    )
    return Backtest(trades, parts, book)


def break_even_multiplier(
    index: pd.DataFrame, vix: pd.DataFrame, bills: pd.DataFrame, settings: dict[str, Any]
) -> float:
    """Return the VIX multiplier at which the average trade makes nothing.

    If at-the-money vol was really below this fraction of VIX, the strategy lost money.
    Returns NaN if the answer is not between 0.4 and 1.5.
    """

    def average(multiplier: float) -> float:
        changed = settings | {"vix_multiplier": multiplier}
        return run_backtest(index, vix, bills, changed).trades["pnl"].mean()

    low, high = 0.4, 1.5
    if average(low) * average(high) > 0:
        return float("nan")
    return float(brentq(average, low, high, xtol=1e-4))


def performance(pnl: pd.Series, trades_per_year: float) -> dict[str, float]:
    """Return the usual statistics for a series of trade results.

    The Sharpe ratio needs no interest rate subtracted, because the trades finance themselves
    and interest is already in the P&L. Drawdown is the largest fall of cumulative P&L.
    """
    total = np.concatenate([[0], pnl.cumsum()])
    return {
        "mean": pnl.mean(),
        "standard_error": pnl.std() / np.sqrt(len(pnl)),
        "volatility": pnl.std() * np.sqrt(trades_per_year),
        "sharpe": pnl.mean() / pnl.std() * np.sqrt(trades_per_year),
        "hit_rate": (pnl > 0).mean(),
        "skewness": pnl.skew(),
        "worst": pnl.min(),
        "max_drawdown": (total - np.maximum.accumulate(total)).min(),
    }

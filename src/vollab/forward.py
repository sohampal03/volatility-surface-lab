"""Find the forward price and discount factor hidden in option prices."""

from collections.abc import Mapping
from typing import Any

import numpy as np
import pandas as pd

# Maturity in years of each FRED Treasury series.
TREASURY_YEARS = {"DGS1MO": 1 / 12, "DGS3MO": 0.25, "DGS6MO": 0.5, "DGS1": 1.0, "DGS2": 2.0}


def treasury_rate(T: float, yields: Mapping[str, float]) -> float:
    """Return the Treasury rate at maturity T, continuously compounded, as a decimal.

    FRED quotes percent yields compounded twice a year, so r = 2 ln(1 + y / 2).
    Between maturities we interpolate in a straight line.
    """
    known = [(years, yields[s]) for s, years in TREASURY_YEARS.items() if s in yields]
    if not known:
        return float("nan")
    maturities, percent = np.array(known).T
    return float(np.interp(T, maturities, 2 * np.log1p(percent / 200)))


def fit_forward(
    quotes: pd.DataFrame, settings: dict[str, Any], yields: Mapping[str, float]
) -> dict[str, Any]:
    """Fit put-call parity, C - P = DF (F - K), for one expiry (Hull chapters 11 and 18).

    Plotted against the strike K, C - P is a straight line with slope -DF and intercept DF F.
    We fit that line near the money. Pairs with tight spreads count for more.

    Returns
    -------
    dict
        ``F``, ``DF``, ``rate`` = -ln(DF) / T, ``rate_error`` (one standard error),
        ``treasury``, ``r_squared``, ``worst_residual``, ``pairs`` and ``note``.
        ``note`` is empty when every check passes.
    """
    T = float(quotes["T"].iloc[0])
    result = dict.fromkeys(
        ["F", "DF", "rate", "rate_error", "treasury", "r_squared", "worst_residual"], np.nan
    ) | {"T": T, "pairs": 0, "note": ""}

    wide = quotes.pivot(index="strike", columns="opt_type", values=["mid", "bid", "ask"])
    if not {"C", "P"} <= set(quotes["opt_type"]):
        return result | {"note": "No call-put pairs"}
    wide = wide.dropna()
    gap = wide["mid"]["C"] - wide["mid"]["P"]
    if not gap.empty:
        at_the_money = gap.abs().idxmin()
        gap = gap[np.abs(gap.index / at_the_money - 1) <= settings["window"]]
    result["pairs"] = len(gap)
    if len(gap) < settings["min_pairs"]:
        return result | {"note": f"Only {len(gap)} call-put pairs near the money"}

    strikes = gap.index.to_numpy()
    spread = (wide["ask"] - wide["bid"]).sum(axis=1).loc[gap.index].to_numpy()
    (slope, intercept), covariance = np.polyfit(strikes, gap, 1, w=1 / spread, cov=True)
    if slope >= 0:
        return result | {"note": "Parity line slopes the wrong way"}

    DF = -slope
    residuals = gap.to_numpy() - (intercept + slope * strikes)
    rate, rate_error = -np.log(DF) / T, np.sqrt(covariance[0, 0]) / DF / T
    treasury = treasury_rate(T, yields)

    notes = []
    broken = int((np.abs(residuals) > spread / 2).sum())
    if broken:
        notes.append(f"{broken} pairs break put-call parity by more than their spread")
    allowed = max(settings["max_rate_gap"], settings["max_standard_errors"] * rate_error)
    if abs(rate - treasury) > allowed:
        notes.append(f"Implied rate is {(rate - treasury) * 1e4:+.0f} bp from Treasury")

    return result | {
        "F": intercept / DF,
        "DF": DF,
        "rate": rate,
        "rate_error": rate_error,
        "treasury": treasury,
        "r_squared": 1 - residuals.var() / gap.to_numpy().var(),
        "worst_residual": np.abs(residuals).max(),
        "note": "; ".join(notes),
    }


def fit_forwards(
    quotes: pd.DataFrame, settings: dict[str, Any], yields: Mapping[str, float]
) -> pd.DataFrame:
    """Fit every smile separately. A smile is one (expiry, root)."""
    if quotes.empty:
        return pd.DataFrame(columns=["expiry", "root", "F", "DF", "T", "note"])
    return pd.DataFrame(
        [
            {"expiry": expiry, "root": root} | fit_forward(group, settings, yields)
            for (expiry, root), group in quotes.groupby(["expiry", "root"])
        ]
    )

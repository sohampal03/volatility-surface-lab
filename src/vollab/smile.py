"""Turn clean quotes into implied volatility points."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from vollab.clean import apply_rules, usable_quotes
from vollab.forward import fit_forwards
from vollab.implied_vol import implied_vol
from vollab.pricing import black76_vega


@dataclass
class Analysis:
    """Everything computed from one snapshot. It can always be rebuilt from the raw data."""

    quotes: pd.DataFrame
    forwards: pd.DataFrame
    points: pd.DataFrame
    removed: dict[str, int]


def smile_points(
    quotes: pd.DataFrame, forwards: pd.DataFrame, settings: dict[str, Any]
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Compute implied vols at the bid, mid and ask, from out-of-the-money options only.

    Puts are used below the forward and calls from the forward up. Out-of-the-money prices are
    all time value, so they carry the cleanest information about volatility.
    Adds k = ln(K / F), ``iv_bid``, ``iv_mid``, ``iv_ask`` and ``vega``.
    """
    table = quotes.merge(forwards[["expiry", "root", "F", "DF"]], on=["expiry", "root"])
    table["k"] = np.log(table["strike"] / table["F"])
    is_call = table["opt_type"] == "C"
    lowest, highest = settings["log_moneyness"]
    rules = {
        "No forward for this expiry": table["F"].notna(),
        "In the money (the other side is used)": is_call == (table["strike"] >= table["F"]),
        "Spread too wide": (table["ask"] - table["bid"]) / table["mid"]
        <= settings["max_relative_spread"],
        "Strike too far away": table["k"].between(lowest, highest),
    }
    points, removed = apply_rules(table, rules)

    market = [points[c].to_numpy() for c in ("F", "strike", "T", "DF")]
    for side in ("bid", "mid", "ask"):
        points[f"iv_{side}"], _ = implied_vol(points[side], *market, points["opt_type"] == "C")
    solved = points[["iv_bid", "iv_mid", "iv_ask"]].notna().all(axis=1)
    points, unsolved = apply_rules(points, {"No implied vol exists": solved})

    F, K, T, DF = (points[c].to_numpy() for c in ("F", "strike", "T", "DF"))
    points["vega"] = black76_vega(F, K, T, points["iv_mid"].to_numpy(), DF)
    points = points.sort_values(["expiry", "root", "strike"], ignore_index=True)
    return points, removed | unsolved


def analyse(
    options: pd.DataFrame,
    quote_ts: pd.Timestamp,
    yields: Mapping[str, float],
    config: dict[str, Any],
) -> Analysis:
    """Run the whole chain: raw quotes, clean quotes, forwards, implied vols."""
    quotes, removed_first = usable_quotes(options, quote_ts, config["cleaning"])
    if quotes.empty:
        columns = ["expiry", "root", "strike", "opt_type", "k", "T", "iv_bid", "iv_mid", "iv_ask"]
        empty = pd.DataFrame(columns=columns)
        no_forwards = fit_forwards(quotes, config["forward"], yields)
        return Analysis(quotes, no_forwards, empty, removed_first)
    forwards = fit_forwards(quotes, config["forward"], yields)
    points, removed_later = smile_points(quotes, forwards, config["cleaning"])
    return Analysis(quotes, forwards, points, removed_first | removed_later)

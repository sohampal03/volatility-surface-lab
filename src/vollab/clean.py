"""Remove quotes that cannot be trusted, and count what each rule removes."""

from typing import Any

import pandas as pd

from vollab.data.yahoo import expiry_time

SECONDS_PER_YEAR = 365 * 24 * 3600


def years_to_expiry(options: pd.DataFrame, quote_ts: pd.Timestamp) -> pd.Series:
    """Return T in years (ACT/365), from the quote time to each option's settlement time."""
    pairs = options[["root", "expiry"]].drop_duplicates()
    years = {
        (root, expiry): (expiry_time(root, expiry) - quote_ts).total_seconds() / SECONDS_PER_YEAR
        for root, expiry in pairs.itertuples(index=False)
    }
    keys = zip(options["root"], options["expiry"], strict=True)
    return pd.Series([years[key] for key in keys], index=options.index)


def usable_quotes(
    options: pd.DataFrame, quote_ts: pd.Timestamp, settings: dict[str, Any]
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Keep live, two-sided quotes, and add their mid price and T.

    Returns
    -------
    quotes, removed
        The surviving rows, and how many rows each rule removed, applied in order.
    """
    quotes = options.assign(
        mid=(options["bid"] + options["ask"]) / 2, T=years_to_expiry(options, quote_ts)
    )
    days_since_trade = (quote_ts - quotes["last_trade_ts"]).dt.total_seconds() / 86400
    rules = {
        "No bid": quotes["bid"] > 0,
        "Ask not above bid": quotes["ask"] > quotes["bid"],
        "Price too small": quotes["mid"] >= settings["min_price"],
        "Not traded recently": days_since_trade <= settings["max_last_trade_days"],
    }
    return apply_rules(quotes, rules)


def apply_rules(
    table: pd.DataFrame, rules: dict[str, pd.Series]
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Apply each keep-rule in order and count the rows it removes."""
    removed = {}
    for name, keep in rules.items():
        kept = table[keep.loc[table.index]]
        removed[name] = len(table) - len(kept)
        table = kept
    return table.reset_index(drop=True), removed

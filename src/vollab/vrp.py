"""The variance risk premium: implied volatility minus what then happened."""

import numpy as np
import pandas as pd

from vollab.realized import following_realized_vol


def premium_table(vix: pd.DataFrame, index: pd.DataFrame, window: int) -> pd.DataFrame:
    """Compare each day's VIX close with the index's realised vol over the next ``window`` days.

    Returns
    -------
    DataFrame
        ``date`` and ``end`` of each window, ``implied`` = VIX / 100, ``realised``,
        ``premium`` = implied - realised (vol), and ``variance_premium`` = implied^2 - realised^2.
        A positive premium means option sellers were paid more than the movement cost them.
    """
    outcome = pd.DataFrame(
        {
            "date": index["date"],
            "end": index["date"].shift(-window),
            "realised": following_realized_vol(index["close"], window),
        }
    )
    implied = pd.DataFrame({"date": vix["date"], "implied": vix["close"] / 100})
    table = implied.merge(outcome, on="date").dropna(ignore_index=True)
    table["premium"] = table["implied"] - table["realised"]
    table["variance_premium"] = table["implied"] ** 2 - table["realised"] ** 2
    return table


def separate_windows(table: pd.DataFrame, window: int, start: int = 0) -> pd.DataFrame:
    """Keep every ``window``-th row, so that no two windows share a day."""
    return table.iloc[start::window].reset_index(drop=True)


def summarise(premium: pd.Series) -> dict[str, float]:
    """Return the headline statistics.

    ``standard_error`` is only valid for separate windows. Overlapping windows share most of
    their days, so they contain far less information than their number suggests.
    """
    return {
        "count": len(premium),
        "mean": premium.mean(),
        "standard_error": premium.std() / np.sqrt(len(premium)),
        "median": premium.median(),
        "share_positive": (premium > 0).mean(),
        "worst": premium.min(),
        "best": premium.max(),
        "skewness": premium.skew(),
    }


def worst_in_period(table: pd.DataFrame, start: str, end: str) -> pd.Series | None:
    """Return the row with the lowest premium among windows starting in the period."""
    rows = table[table["date"].between(start, end)]
    return None if rows.empty else rows.loc[rows["premium"].idxmin()]

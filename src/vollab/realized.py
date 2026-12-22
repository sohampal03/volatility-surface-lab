"""Realised volatility: how much the index actually moved."""

import numpy as np
import pandas as pd

TRADING_DAYS = 252  # per year


def following_realized_vol(close: pd.Series, window: int) -> pd.Series:
    """Return, for each day, the realised vol of the NEXT ``window`` trading days.

    vol = sqrt(252 / window x sum of squared daily log returns)   (Hull chapter 15)

    The day's own return is not included, because it is already known when VIX is read at the
    close. We do not subtract the average return. It is tiny over a month, and this matches how
    a variance swap is settled. The last ``window`` days are NaN: their future is not known yet.
    """
    squared_returns = np.log(close / close.shift(1)) ** 2
    past_sum = squared_returns.rolling(window).sum()
    # Rolling sums can leave tiny negative rounding errors, hence the clip.
    return np.sqrt(TRADING_DAYS / window * past_sum.shift(-window).clip(lower=0))

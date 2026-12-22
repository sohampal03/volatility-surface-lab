"""Check fitted curves and raw quotes for static arbitrage. Nothing is repaired here."""

import numpy as np
import pandas as pd
from numpy.typing import ArrayLike

from vollab.pricing import normal_density
from vollab.svi import SVI


def density(curve: SVI, k: ArrayLike) -> np.ndarray:
    """Return the risk-neutral density of ln(S_T / F): g(k) n(d2) / sqrt(w)."""
    root_w = np.sqrt(curve.total_variance(k))
    d2 = -np.asarray(k) / root_w - root_w / 2
    return curve.g(k) * normal_density(d2) / root_w


def calendar_gaps(earlier: SVI, later: SVI, k: ArrayLike) -> np.ndarray:
    """Return w_later(k) - w_earlier(k). Negative values mean calendar arbitrage.

    Total variance can only build up as time passes, so it may never fall with maturity.
    """
    return later.total_variance(k) - earlier.total_variance(k)


def quote_violations(quotes: pd.DataFrame) -> dict[str, int]:
    """Count arbitrages in the raw quotes of one smile, trading at the bid and ask.

    ``order``: a call must not cost more than a call with a lower strike (puts the reverse).
    ``convexity``: buying the two outer strikes and selling the middle one must cost money.
    Using bid and ask, not mids, means only trades that could really be done are counted.
    """
    order = convexity = 0
    for option_type, side in quotes.groupby("opt_type"):
        # Walk from the most valuable strike to the least valuable.
        side = side.sort_values("strike", ascending=option_type == "C")
        K, bid, ask = (side[c].to_numpy() for c in ("strike", "bid", "ask"))
        order += int((bid[1:] > ask[:-1]).sum())
        weight = (K[2:] - K[1:-1]) / (K[2:] - K[:-2])
        convexity += int((weight * ask[:-2] + (1 - weight) * ask[2:] < bid[1:-1]).sum())
    return {"order": order, "convexity": convexity}

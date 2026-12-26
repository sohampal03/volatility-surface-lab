"""The user's own option position: its value, Greeks and next-day P&L."""

from dataclasses import dataclass

import numpy as np

from vollab.pricing import bsm_greeks, bsm_price
from vollab.svi import SVI

MULTIPLIER = 100  # one SPX contract pays 100 dollars per index point


@dataclass(frozen=True)
class Position:
    """Contracts of one option. ``quantity`` is positive if bought and negative if sold.

    ``expiry`` is a smile label such as "19 Mar 2027 (SPX)".
    """

    option_type: str
    strike: float
    expiry: str
    quantity: int

    def __post_init__(self) -> None:
        if self.option_type not in ("C", "P"):
            raise ValueError("The option must be a call or a put")
        if not self.strike > 0:
            raise ValueError("Strike must be above zero")
        if self.quantity == 0:
            raise ValueError("Quantity cannot be zero")

    @property
    def is_call(self) -> bool:
        return self.option_type == "C"

    def __str__(self) -> str:
        kind = "call" if self.is_call else "put"
        return f"{self.quantity:+d} x {self.strike:,.0f} {kind}, {self.expiry}"


def _rates(T: float, F: float, DF: float, spot: float) -> tuple[float, float]:
    """Return the interest rate and dividend yield that agree with the forward and DF.

    r = -ln(DF) / T, and F = S exp((r - q) T) gives q = r - ln(F / S) / T.
    """
    r = -np.log(DF) / T
    return r, r - np.log(F / spot) / T


def value_position(
    position: Position, curve: SVI, T: float, F: float, DF: float, spot: float
) -> dict[str, float]:
    """Value a position with the fitted smile (Hull chapters 15, 17 and 19).

    Returns
    -------
    dict
        ``k``, ``vol`` and ``price`` describe one option, with the price in index points.
        The rest are for the whole position, in dollars: ``value``, ``delta`` (per index
        point), ``gamma`` (change of delta per index point), ``vega`` (per vol point) and
        ``theta`` (per calendar day).
    """
    k = float(np.log(position.strike / F))
    vol = float(curve.vol(k, T))
    r, q = _rates(T, F, DF, spot)
    inputs = (spot, position.strike, T, vol, r, q, position.is_call)
    price, greeks = float(bsm_price(*inputs)), bsm_greeks(*inputs)
    size = position.quantity * MULTIPLIER
    return {
        "k": k,
        "vol": vol,
        "price": price,
        "value": price * size,
        "delta": float(greeks["delta"]) * size,
        "gamma": float(greeks["gamma"]) * size,
        "vega": float(greeks["vega"]) / 100 * size,
        "theta": float(greeks["theta"]) / 365 * size,
    }


def next_day_pnl(
    position: Position,
    moves: np.ndarray,
    vol_change: float,
    days: float,
    curve: SVI,
    T: float,
    F: float,
    DF: float,
    spot: float,
) -> dict[str, np.ndarray]:
    """Reprice the position after the index moves, and compare with and without a delta hedge.

    Parameters
    ----------
    moves
        Index moves as decimals (-0.02 = down 2%).
    vol_change
        Change in this option's implied vol, as a decimal. The vol otherwise stays the same.
    days
        Calendar days that pass, less than the time left.

    Returns
    -------
    dict
        ``unhedged`` and ``hedged`` P&L in dollars. The hedge is set once at the start and not
        changed, and interest and dividends on it are ignored.
    """
    now = value_position(position, curve, T, F, DF, spot)
    r, q = _rates(T, F, DF, spot)
    later_spot = spot * (1 + np.asarray(moves))
    later = bsm_price(
        later_spot,
        position.strike,
        max(T - days / 365, 0.0),
        max(now["vol"] + vol_change, 1e-4),
        r,
        q,
        position.is_call,
    )
    unhedged = (later - now["price"]) * position.quantity * MULTIPLIER
    return {"unhedged": unhedged, "hedged": unhedged - now["delta"] * (later_spot - spot)}

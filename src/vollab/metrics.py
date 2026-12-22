"""The numbers a volatility trader quotes, read from the fitted curves."""

import numpy as np
from numpy.typing import ArrayLike
from scipy.optimize import brentq
from scipy.special import ndtri  # the inverse of the normal distribution function

from vollab.svi import SVI


def delta_strike(curve: SVI, delta: float, is_call: bool, k_range: tuple[float, float]) -> float:
    """Return the log-moneyness k whose option has the given delta (0.25 means 25-delta).

    We use the undiscounted forward delta: N(d1) for a call and N(d1) - 1 for a put, with
    d1 = -k / sqrt(w) + sqrt(w) / 2. Delta depends on the vol, and the vol depends on the
    strike, so the answer must be searched for. Returns NaN if the strike is not between the
    forward and the last quoted strike, because beyond the quotes the curve is only a guess.
    """
    target = ndtri(delta if is_call else 1 - delta)

    def miss(k: float) -> float:
        root_w = np.sqrt(curve.total_variance(k))
        return -k / root_w + root_w / 2 - target

    low, high = (0.0, k_range[1]) if is_call else (k_range[0], 0.0)
    if low >= high or miss(low) * miss(high) > 0:
        return float("nan")
    return float(brentq(miss, low, high, xtol=1e-12))


def desk_measures(curve: SVI, T: float, k_range: tuple[float, float]) -> dict[str, float]:
    """Summarise one smile. Vols are decimals.

    Returns
    -------
    dict
        ``atm_vol``: vol at k = 0, where the strike equals the forward.
        ``rr25``: risk reversal, vol(25-delta call) - vol(25-delta put). Measures the tilt.
        ``bf25``: butterfly, average of those two vols - ``atm_vol``. Measures the curvature.
        ``skew_slope``: d(vol)/dk at k = 0, equal to w'(0) / (2 vol T).
        ``k_put``, ``k_call``: where the two 25-delta strikes are.
    """
    atm_vol = float(curve.vol(0, T))
    k_put = delta_strike(curve, 0.25, False, k_range)
    k_call = delta_strike(curve, 0.25, True, k_range)
    put_vol, call_vol = float(curve.vol(k_put, T)), float(curve.vol(k_call, T))
    slope, _ = curve.derivatives(0)
    return {
        "atm_vol": atm_vol,
        "rr25": call_vol - put_vol,
        "bf25": (call_vol + put_vol) / 2 - atm_vol,
        "skew_slope": float(slope) / (2 * atm_vol * T),
        "k_put": k_put,
        "k_call": k_call,
    }


def constant_maturity_vol(days: float, years: ArrayLike, vols: ArrayLike) -> float:
    """Return the at-the-money vol for a fixed number of days, between listed expiries.

    We interpolate total variance vol^2 T in a straight line, because variance adds up over
    time and vol does not. Returns NaN outside the listed expiries.
    """
    order = np.argsort(years)
    years, vols = np.asarray(years)[order], np.asarray(vols)[order]
    T = days / 365
    variance = np.interp(T, years, vols**2 * years, left=np.nan, right=np.nan)
    return float(np.sqrt(variance / T))


def whole_smile_vol(strikes: ArrayLike, prices: ArrayLike, DF: float, T: float) -> float:
    """Return the vol of the whole smile, using the idea behind VIX (Hull chapter 26).

    vol^2 = 2 / (DF T) x integral of (out-of-the-money price / K^2) dK

    This is the fair rate of a variance swap. It needs no model and no fitted curve, only
    out-of-the-money prices sorted by strike. The 1/K^2 gives most weight to low strikes, so
    expensive crash puts push it above the at-the-money vol.
    """
    strikes = np.asarray(strikes)
    variance = 2 / (DF * T) * np.trapezoid(np.asarray(prices) / strikes**2, strikes)
    return float(np.sqrt(variance))

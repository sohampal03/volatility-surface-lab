"""Option prices and Greeks. Every function accepts single numbers or numpy arrays.

Units: vol and rates are decimals (0.20 = 20%), T is in years, prices are in index points.
Chapter numbers refer to Hull, *Options, Futures and Other Derivatives*, 11th edition.
"""

import numpy as np
from numpy.typing import ArrayLike
from scipy.special import ndtr  # the standard normal distribution function N(x)


def normal_density(x: ArrayLike) -> np.ndarray:
    """Return n(x) = exp(-x^2 / 2) / sqrt(2 pi)."""
    return np.exp(-0.5 * np.square(x)) / np.sqrt(2 * np.pi)


def d1_d2(F: ArrayLike, K: ArrayLike, T: ArrayLike, sigma: ArrayLike) -> tuple:
    """Return d1 = [ln(F/K) + sigma^2 T / 2] / (sigma sqrt(T)) and d2 = d1 - sigma sqrt(T).

    With no time or no vol left the outcome is certain, so d1 and d2 become plus or minus
    infinity (or zero exactly at the money).
    """
    log_moneyness = np.log(np.divide(F, K))
    total_vol = np.asarray(sigma) * np.sqrt(T)
    certain = np.where(log_moneyness == 0, 0.0, np.copysign(np.inf, log_moneyness))
    with np.errstate(divide="ignore", invalid="ignore"):
        d1 = np.where(total_vol > 0, log_moneyness / total_vol + total_vol / 2, certain)
    return d1, d1 - total_vol


def black76_price(
    F: ArrayLike, K: ArrayLike, T: ArrayLike, sigma: ArrayLike, DF: ArrayLike, is_call: ArrayLike
) -> np.ndarray:
    """Price a European option from its forward price (Black-76, Hull chapter 18).

    call = DF [F N(d1) - K N(d2)],  put = DF [K N(-d2) - F N(-d1)]

    ``sign`` is +1 for calls and -1 for puts, which turns both formulas into one.
    """
    d1, d2 = d1_d2(F, K, T, sigma)
    sign = np.where(is_call, 1, -1)
    return DF * sign * (F * ndtr(sign * d1) - K * ndtr(sign * d2))


def forward_delta(
    F: ArrayLike, K: ArrayLike, T: ArrayLike, sigma: ArrayLike, is_call: ArrayLike
) -> np.ndarray:
    """Return the undiscounted forward delta: N(d1) for calls, -N(-d1) for puts.

    This is the convention used for the 25-delta measures.
    """
    d1, _ = d1_d2(F, K, T, sigma)
    sign = np.where(is_call, 1, -1)
    return sign * ndtr(sign * d1)


def black76_vega(
    F: ArrayLike, K: ArrayLike, T: ArrayLike, sigma: ArrayLike, DF: ArrayLike
) -> np.ndarray:
    """Return DF F n(d1) sqrt(T): the price change per 1.00 of vol, same for calls and puts."""
    d1, _ = d1_d2(F, K, T, sigma)
    return DF * F * normal_density(d1) * np.sqrt(T)


def bsm_price(
    S: ArrayLike,
    K: ArrayLike,
    T: ArrayLike,
    sigma: ArrayLike,
    r: ArrayLike,
    q: ArrayLike,
    is_call: ArrayLike,
) -> np.ndarray:
    """Price a European option from its spot price (Black-Scholes-Merton, Hull chapters 15, 17).

    This is Black-76 with F = S exp((r - q) T) and DF = exp(-r T).
    ``r`` is the interest rate and ``q`` the dividend yield, both continuously compounded.
    """
    T = np.asarray(T, dtype=float)
    forward = S * np.exp((np.asarray(r) - q) * T)
    return black76_price(forward, K, T, sigma, np.exp(-np.asarray(r) * T), is_call)


def bsm_greeks(
    S: ArrayLike,
    K: ArrayLike,
    T: ArrayLike,
    sigma: ArrayLike,
    r: ArrayLike,
    q: ArrayLike,
    is_call: ArrayLike,
) -> dict[str, np.ndarray]:
    """Return the Greeks of a long option (Hull chapter 19).

    Returns
    -------
    dict
        ``delta``: per 1 point of spot (spot delta, includes the dividend discount).
        ``gamma``: change in delta per 1 point of spot.
        ``vega``: per 1.00 of vol. Divide by 100 for one vol point.
        ``theta``: per year of time passing. Divide by 365 for one calendar day.
        ``rho``: per 1.00 of interest rate. Divide by 100 for one percentage point.
    """
    T, sigma = np.asarray(T, dtype=float), np.asarray(sigma, dtype=float)
    if np.any(T <= 0) or np.any(sigma <= 0):
        raise ValueError("Greeks need T > 0 and sigma > 0")

    r, q = np.asarray(r), np.asarray(q)
    d1, d2 = d1_d2(S * np.exp((r - q) * T), K, T, sigma)
    sign = np.where(is_call, 1, -1)
    spot_pv, strike_pv = S * np.exp(-q * T), K * np.exp(-r * T)
    density = normal_density(d1)

    return {
        "delta": sign * np.exp(-q * T) * ndtr(sign * d1),
        "gamma": np.exp(-q * T) * density / (S * sigma * np.sqrt(T)),
        "vega": spot_pv * density * np.sqrt(T),
        "theta": -spot_pv * density * sigma / (2 * np.sqrt(T))
        + sign * (q * spot_pv * ndtr(sign * d1) - r * strike_pv * ndtr(sign * d2)),
        "rho": sign * strike_pv * T * ndtr(sign * d2),
    }

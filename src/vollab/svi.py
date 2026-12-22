"""Fit one smooth SVI curve through each volatility smile (Gatheral and Jacquier, 2014)."""

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike
from scipy.optimize import least_squares

NARROWEST_SPREAD = 1e-4  # 0.01 vol points, so no single quote gets unlimited weight
WIDE_GRID = np.linspace(-1.5, 1.5, 301)  # where the optional repair looks for arbitrage
PENALTY = 1e3  # cost of negative g in the repair, large compared with a normal miss
SAFETY = 1e-3  # the repair aims slightly above zero, because the penalty is not a hard wall


@dataclass(frozen=True)
class SVI:
    """The raw SVI curve for total variance w = vol^2 T, at log-moneyness k = ln(K/F).

    w(k) = a + b [rho (k - m) + sqrt((k - m)^2 + sigma^2)]

    ``a`` sets the level, ``b`` the steepness of the wings, ``rho`` the tilt, ``m`` the
    left-right position and ``sigma`` how rounded the bottom is.
    """

    a: float
    b: float
    rho: float
    m: float
    sigma: float

    def total_variance(self, k: ArrayLike) -> np.ndarray:
        """Return w(k)."""
        x = np.asarray(k) - self.m
        return self.a + self.b * (self.rho * x + np.hypot(x, self.sigma))

    def vol(self, k: ArrayLike, T: float) -> np.ndarray:
        """Return the implied vol sqrt(w / T) as a decimal."""
        return np.sqrt(np.maximum(self.total_variance(k), 0) / T)

    def derivatives(self, k: ArrayLike) -> tuple[np.ndarray, np.ndarray]:
        """Return w'(k) and w''(k)."""
        x = np.asarray(k) - self.m
        root = np.hypot(x, self.sigma)
        return self.b * (self.rho + x / root), self.b * self.sigma**2 / root**3

    def g(self, k: ArrayLike) -> np.ndarray:
        """Return Gatheral's g(k). Negative values mean butterfly arbitrage.

        g = (1 - k w' / (2w))^2 - (w'^2 / 4)(1/w + 1/4) + w'' / 2

        g has the same sign as the probability density hidden in the smile, and a probability
        cannot be negative.
        """
        k = np.asarray(k)
        w = np.maximum(self.total_variance(k), 1e-12)
        slope, curvature = self.derivatives(k)
        return (1 - k * slope / (2 * w)) ** 2 - slope**2 / 4 * (1 / w + 0.25) + curvature / 2


@dataclass(frozen=True)
class Fit:
    """A fitted curve and how good it is. ``rmse`` is in vol decimals (0.01 = 1 vol point)."""

    curve: SVI
    rmse: float
    inside_spread: float
    converged: bool


def _to_curve(x: np.ndarray) -> SVI:
    """Turn the five search variables into a curve that always obeys the limits.

    We search over the lowest variance and a wing fraction between 0 and 1, instead of ``a``
    and ``b``. Then "variance is never negative" and Roger Lee's wing limit
    b (1 + |rho|) <= 2 hold automatically.
    """
    lowest_variance, wing_fraction, rho, m, sigma = x
    b = 2 * wing_fraction / (1 + abs(rho))
    return SVI(lowest_variance - b * sigma * np.sqrt(1 - rho**2), b, rho, m, sigma)


def fit_svi(
    k: np.ndarray,
    iv_bid: np.ndarray,
    iv_mid: np.ndarray,
    iv_ask: np.ndarray,
    T: float,
    repair: bool = False,
) -> Fit:
    """Fit SVI by least squares on vols, weighting each quote by 1 / its bid-ask vol width.

    The search can stop at a poor local answer, so it runs from several starting points and
    keeps the best. ``m`` must stay inside the quoted strikes. Index quotes barely cover the
    right-hand side of the smile, and without this limit the curve explodes where nobody quotes.

    With ``repair=True`` the search is also punished wherever g(k) < 0. This removes butterfly
    arbitrage, at the price of a slightly worse fit. It is optional so it never hides a problem.
    """
    k, iv_bid, iv_mid, iv_ask = (np.asarray(x, dtype=float) for x in (k, iv_bid, iv_mid, iv_ask))
    if k.size < 5:
        raise ValueError("SVI has five parameters, so it needs at least five quotes")
    width = np.maximum(iv_ask - iv_bid, NARROWEST_SPREAD)
    variance = iv_mid**2 * T

    def misses(x: np.ndarray) -> np.ndarray:
        curve = _to_curve(x)
        miss = (curve.vol(k, T) - iv_mid) / width
        if not repair:
            return miss
        return np.append(miss, PENALTY * np.minimum(curve.g(WIDE_GRID) - SAFETY, 0))

    lower = [0, 0, -0.999, k.min(), 1e-4]
    upper = [variance.max(), 1, 0.999, k.max(), 2]
    starts = [
        [0.5 * variance.min(), 0.05, rho, m, sigma]
        for rho in (-0.7, 0.0)
        for m in (0.5 * k.max(), 0.9 * k.max())
        for sigma in (0.05, 0.3)
    ]
    # x_scale="jac" lets the search handle variables of very different sizes.
    results = [
        least_squares(misses, start, bounds=(lower, upper), x_scale="jac", max_nfev=500)
        for start in starts
    ]
    best = min(results, key=lambda r: r.cost)
    curve = _to_curve(best.x)
    fitted = curve.vol(k, T)
    return Fit(
        curve=curve,
        rmse=float(np.sqrt(np.mean((fitted - iv_mid) ** 2))),
        inside_spread=float(np.mean((fitted >= iv_bid) & (fitted <= iv_ask))),
        converged=bool(best.success),
    )

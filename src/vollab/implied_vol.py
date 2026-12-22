"""Find the volatility that makes the Black-76 price equal the market price."""

import numpy as np
from numpy.typing import ArrayLike

from vollab.pricing import black76_price, black76_vega

LOWEST_VOL, HIGHEST_VOL = 1e-4, 5.0
MAX_STEPS = 100
STEP_TOLERANCE = 1e-12
PRICE_TOLERANCE = 1e-9  # as a fraction of the discounted forward


def implied_vol(
    price: ArrayLike, F: ArrayLike, K: ArrayLike, T: ArrayLike, DF: ArrayLike, is_call: ArrayLike
) -> tuple[np.ndarray, np.ndarray]:
    """Solve black76_price(sigma) = price for sigma (Hull chapters 15 and 20).

    Newton-Raphson moves by (price error) / vega, which is very fast. Alongside it we keep a
    low and a high vol that always bracket the answer. If a Newton step would leave the
    bracket, we go to its midpoint instead (bisection), so the search cannot run away.

    Returns
    -------
    vol, reason
        ``vol`` is a decimal, or NaN if there is no answer. ``reason`` is "ok",
        "invalid_input", "below_intrinsic", "above_maximum", "vol_out_of_range"
        or "no_convergence".
    """
    price, F, K, T, DF = (np.asarray(x, dtype=float) for x in (price, F, K, T, DF))
    price, F, K, T, DF, is_call = np.broadcast_arrays(price, F, K, T, DF, is_call)

    valid = np.isfinite(price) & (F > 0) & (K > 0) & (T > 0) & (DF > 0)
    # Swap bad inputs for harmless ones so the arithmetic runs; they are labelled at the end.
    F, K, T, DF = (np.where(valid, x, 1.0) for x in (F, K, T, DF))

    least = DF * np.maximum(np.where(is_call, F - K, K - F), 0)
    most = DF * np.where(is_call, F, K)

    low, high = np.full(price.shape, LOWEST_VOL), np.full(price.shape, HIGHEST_VOL)
    in_range = (price >= black76_price(F, K, T, low, DF, is_call)) & (
        price <= black76_price(F, K, T, high, DF, is_call)
    )

    # Start where vega is largest: sigma = sqrt(2 |ln(F/K)| / T).
    vol = np.clip(np.sqrt(2 * np.abs(np.log(F / K)) / T), 0.05, HIGHEST_VOL)
    for _ in range(MAX_STEPS):
        error = black76_price(F, K, T, vol, DF, is_call) - price
        low, high = np.where(error < 0, vol, low), np.where(error > 0, vol, high)
        with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
            newton = vol - error / black76_vega(F, K, T, vol, DF)
        inside = (newton >= low) & (newton <= high)
        new_vol = np.where(inside, newton, (low + high) / 2)
        finished = np.abs(new_vol - vol) < STEP_TOLERANCE
        vol = new_vol
        if np.all(finished | ~valid | ~in_range):
            break

    miss = np.abs(black76_price(F, K, T, vol, DF, is_call) - price)
    reason = np.select(
        [~valid, price <= least, price >= most, ~in_range, miss > PRICE_TOLERANCE * DF * F],
        ["invalid_input", "below_intrinsic", "above_maximum", "vol_out_of_range", "no_convergence"],
        default="ok",
    )
    return np.where(reason == "ok", vol, np.nan), reason

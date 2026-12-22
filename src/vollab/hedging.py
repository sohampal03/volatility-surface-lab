"""Sell a one-month straddle and hedge it with the index. Works on many paths at once.

Signs: positive = long. The book is -1 call, -1 put and ``hedge`` units of the index.
All amounts are in index points for one straddle. Arrays have one row per path (or trade) and
one column per day.
"""

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike

from vollab.pricing import bsm_greeks, bsm_price


@dataclass(frozen=True)
class HedgedBook:
    """The full record of one hedged straddle per row. Days run from 0 to n.

    ``spot``, ``implied`` and ``straddle`` (the value of one straddle) have n + 1 columns.
    ``hedge``, ``cash``, ``costs`` and ``pnl`` have n: column t covers day t to day t + 1.
    """

    spot: np.ndarray
    implied: np.ndarray
    strike: np.ndarray
    years_left: np.ndarray
    r: np.ndarray
    q: float
    dt: float
    straddle: np.ndarray
    hedge: np.ndarray
    cash: np.ndarray
    costs: np.ndarray
    pnl: np.ndarray
    final_account: np.ndarray


def simulate_prices(
    start: float,
    vol: float,
    drift: float,
    dt: float,
    steps: int,
    paths: int,
    rng: np.random.Generator,
) -> np.ndarray:
    """Simulate geometric Brownian motion (Hull chapters 14 and 21).

    ln S moves by (drift - vol^2 / 2) dt + vol sqrt(dt) Z each step.
    """
    moves = (drift - vol**2 / 2) * dt + vol * np.sqrt(dt) * rng.standard_normal((paths, steps))
    log_path = np.cumsum(np.hstack([np.zeros((paths, 1)), moves]), axis=1)
    return start * np.exp(log_path)


def straddle_greeks(
    S: ArrayLike, K: ArrayLike, T: ArrayLike, vol: ArrayLike, r: ArrayLike, q: ArrayLike
) -> dict[str, np.ndarray]:
    """Return the Greeks of one LONG straddle: call plus put."""
    call, put = (bsm_greeks(S, K, T, vol, r, q, is_call) for is_call in (True, False))
    return {name: call[name] + put[name] for name in call}


def hedge_short_straddle(
    spot: np.ndarray,
    implied: np.ndarray,
    r: ArrayLike,
    q: float,
    dt: float,
    every: int = 1,
    band: float | None = None,
    hedge_cost: float = 0.0,
    option_half_spread: float = 0.0,
) -> HedgedBook:
    """Sell a straddle struck at the forward on day 0, hedge it, and hold it to expiry.

    Parameters
    ----------
    spot, implied
        Index level and implied vol, one row per path and one column per day. The last column
        is the expiry day.
    r, q
        Interest rate (a number, or one per path) and dividend yield, as decimals per year.
    dt
        Length of one step in years. Use the same clock for ``dt`` and the vols: 1/252 for
        trading days.
    every, band
        Hedge every ``every`` steps. If ``band`` is given, hedge instead only when the book's
        delta has drifted by more than ``band``.
    hedge_cost
        Cost per unit of index value traded (0.0001 = 1 basis point).
    option_half_spread
        Part of the premium lost by selling at the bid. There is no exit cost for the options,
        because they are cash-settled at expiry.
    """
    paths, days = spot.shape
    steps = days - 1
    r = np.broadcast_to(np.asarray(r, dtype=float), (paths,))
    years_left = np.arange(steps, -1, -1) * dt
    strike = spot[:, 0] * np.exp((r - q) * years_left[0])

    rate, K = r[:, None], strike[:, None]
    straddle = sum(
        bsm_price(spot, K, years_left, implied, rate, q, is_call) for is_call in (True, False)
    )
    live = slice(None, -1)
    delta = straddle_greeks(spot[:, live], K, years_left[live], implied[:, live], rate, q)["delta"]

    hedge, cash, costs, pnl = (np.zeros((paths, steps)) for _ in range(4))
    held = np.zeros(paths)
    account = straddle[:, 0].copy()  # the premium received
    for t in range(steps):
        # The short straddle has delta -delta[t], so holding +delta[t] of the index cancels it.
        if t == 0:
            trade_now = np.ones(paths, dtype=bool)
        elif band is None:
            trade_now = np.full(paths, t % every == 0)
        else:
            trade_now = np.abs(held - delta[:, t]) > band
        target = np.where(trade_now, delta[:, t], held)

        costs[:, t] = np.abs(target - held) * spot[:, t] * hedge_cost
        if t == 0:
            costs[:, t] += option_half_spread * straddle[:, 0]
        account -= (target - held) * spot[:, t] + costs[:, t]
        held = target
        hedge[:, t], cash[:, t] = held, account

        income = account * np.expm1(r * dt) + held * spot[:, t] * np.expm1(q * dt)
        account = account + income
        if t == steps - 1:  # sell the hedge at expiry
            closing = np.abs(held) * spot[:, -1] * hedge_cost
            costs[:, t] += closing
            account = account - closing
        pnl[:, t] = (
            -(straddle[:, t + 1] - straddle[:, t])
            + held * (spot[:, t + 1] - spot[:, t])
            + income
            - costs[:, t]
        )

    return HedgedBook(
        spot=spot,
        implied=implied,
        strike=strike,
        years_left=years_left,
        r=r,
        q=q,
        dt=dt,
        straddle=straddle,
        hedge=hedge,
        cash=cash,
        costs=costs,
        pnl=pnl,
        final_account=account + held * spot[:, -1] - straddle[:, -1],
    )

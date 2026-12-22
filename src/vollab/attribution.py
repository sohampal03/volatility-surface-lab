"""Explain a hedged book's daily P&L with the Greeks (Hull chapter 19)."""

import numpy as np

from vollab.hedging import HedgedBook, straddle_greeks


def _start_of_day_greeks(book: HedgedBook) -> dict[str, np.ndarray]:
    """Return the Greeks of one long straddle at the start of each day."""
    return straddle_greeks(
        book.spot[:, :-1],
        book.strike[:, None],
        book.years_left[:-1],
        book.implied[:, :-1],
        book.r[:, None],
        book.q,
    )


def attribute(book: HedgedBook) -> dict[str, np.ndarray]:
    """Split each day's P&L into its causes. The parts add up exactly to ``book.pnl``.

    With dS the index move, dvol the implied vol move and book Greeks = -1 x straddle Greeks:

    - ``delta``: (book delta + hedge) dS. Zero on days when the hedge was just reset.
    - ``gamma``: 1/2 gamma dS^2. Always a loss for a short straddle.
    - ``theta``: theta dt. Normally a gain for a short straddle.
    - ``vega``: vega dvol. A loss when implied vol rises.
    - ``carry``: interest on the cash and dividends on the hedge.
    - ``costs``: trading costs.
    - ``residual``: everything the Greeks miss, such as very large moves.
    """
    greeks = {name: -value for name, value in _start_of_day_greeks(book).items()}
    dS, dvol = np.diff(book.spot, axis=1), np.diff(book.implied, axis=1)
    parts = {
        "delta": (greeks["delta"] + book.hedge) * dS,
        "gamma": 0.5 * greeks["gamma"] * dS**2,
        "theta": greeks["theta"] * book.dt,
        "vega": greeks["vega"] * dvol,
        "carry": book.cash * np.expm1(book.r[:, None] * book.dt)
        + book.hedge * book.spot[:, :-1] * np.expm1(book.q * book.dt),
        "costs": -book.costs,
    }
    parts["residual"] = book.pnl - sum(parts.values())
    return parts


def gamma_theta_edge(book: HedgedBook, realised: float | np.ndarray) -> np.ndarray:
    """Return the P&L that theory expects each day from selling vol too high or too low.

    edge = 1/2 gamma S^2 (implied^2 - realised^2) dt, with the straddle's positive gamma.
    """
    gamma = _start_of_day_greeks(book)["gamma"]
    spot, implied = book.spot[:, :-1], book.implied[:, :-1]
    return 0.5 * gamma * spot**2 * (implied**2 - np.square(realised)) * book.dt

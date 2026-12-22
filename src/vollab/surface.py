"""Join the fitted smiles into one surface, and report every arbitrage check."""

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from vollab.arbitrage import calendar_gaps, quote_violations
from vollab.metrics import constant_maturity_vol, desk_measures, whole_smile_vol
from vollab.svi import WIDE_GRID, Fit, fit_svi


def smile_label(expiry: pd.Timestamp, root: str) -> str:
    """Name one smile, for example "19 Mar 2027 (SPX)"."""
    return f"{expiry:%d %b %Y} ({root})"


@dataclass(frozen=True)
class Slice:
    """One fitted smile. A negative ``worst_g`` means butterfly arbitrage."""

    expiry: pd.Timestamp
    root: str
    T: float
    points: pd.DataFrame
    fit: Fit
    worst_g_inside: float
    worst_g_anywhere: float
    violations: dict[str, int]

    @property
    def label(self) -> str:
        return smile_label(self.expiry, self.root)

    @property
    def k_range(self) -> tuple[float, float]:
        """The lowest and highest quoted log-moneyness used in the fit."""
        return self.points["k"].min(), self.points["k"].max()


def fit_surface(
    points: pd.DataFrame, settings: dict[str, Any], repair: bool = False
) -> tuple[list[Slice], list[str]]:
    """Fit every smile, shortest first. Also return the labels of any that were too thin.

    Strikes more than ``max_standard_deviations`` away are left out, where one standard
    deviation is about (at-the-money vol) x sqrt(T). Their prices are close to zero, so their
    vols say little.
    """
    slices, skipped = [], []
    for (expiry, root), smile in points.groupby(["expiry", "root"]):
        T = float(smile["T"].iloc[0])
        at_the_money = smile["iv_mid"].iloc[smile["k"].abs().argmin()]
        limit = settings["max_standard_deviations"] * at_the_money * np.sqrt(T)
        smile = smile[smile["k"].abs() <= limit]
        if len(smile) < settings["min_points"]:
            skipped.append(smile_label(expiry, root))
            continue
        fit = fit_svi(smile["k"], smile["iv_bid"], smile["iv_mid"], smile["iv_ask"], T, repair)
        inside = np.linspace(smile["k"].min(), smile["k"].max(), 501)
        slices.append(
            Slice(
                expiry=expiry,
                root=root,
                T=T,
                points=smile,
                fit=fit,
                worst_g_inside=float(fit.curve.g(inside).min()),
                worst_g_anywhere=float(fit.curve.g(WIDE_GRID).min()),
                violations=quote_violations(smile),
            )
        )
    return sorted(slices, key=lambda s: s.T), skipped


def one_per_date(slices: list[Slice]) -> list[Slice]:
    """Where SPX and SPXW share a date, keep the smile with more quotes."""
    best: dict[pd.Timestamp, Slice] = {}
    for item in slices:
        if item.expiry not in best or len(item.points) > len(best[item.expiry].points):
            best[item.expiry] = item
    return list(best.values())


def measures_report(slices: list[Slice]) -> pd.DataFrame:
    """Return the desk measures of every smile, one row each."""
    return pd.DataFrame(
        [
            {"label": s.label, "expiry": s.expiry, "days": s.T * 365, "T": s.T}
            | desk_measures(s.fit.curve, s.T, s.k_range)
            for s in slices
        ]
    )


def whole_smile_vols(slices: list[Slice], points: pd.DataFrame) -> list[float]:
    """Return the VIX-style vol of each smile, using all its cleaned quotes."""
    vols = []
    for s in slices:
        mine = points[(points["expiry"] == s.expiry) & (points["root"] == s.root)]
        mine = mine.sort_values("strike")
        vols.append(whole_smile_vol(mine["strike"], mine["mid"], mine["DF"].iloc[0], s.T))
    return vols


def at_the_money_to_vix(measures: pd.DataFrame, vix: pd.DataFrame, quote_ts: pd.Timestamp) -> float:
    """Return 30-day at-the-money vol / VIX, or NaN if VIX is from a different day."""
    if vix.empty or measures.empty:
        return float("nan")
    if vix["date"].iloc[-1].date() != quote_ts.tz_convert("America/New_York").date():
        return float("nan")
    vol = constant_maturity_vol(30, measures["T"], measures["atm_vol"])
    return vol * 100 / vix["close"].iloc[-1]


def calendar_report(slices: list[Slice]) -> pd.DataFrame:
    """Compare each smile with the next one, over the strikes quoted in both.

    ``gap`` is the smallest rise in total variance and ``k`` is where it happens. A negative
    gap means calendar arbitrage. ``vol_points`` is the same gap in vol points at the later
    expiry, and ``fit_error`` is the two fits' combined RMSE, to judge whether it matters.
    """
    rows = []
    for earlier, later in zip(slices, slices[1:], strict=False):
        low = max(earlier.k_range[0], later.k_range[0])
        high = min(earlier.k_range[1], later.k_range[1])
        k = np.linspace(low, high, 501)
        gaps = calendar_gaps(earlier.fit.curve, later.fit.curve, k)
        worst = int(gaps.argmin())
        vol_gap = later.fit.curve.vol(k[worst], later.T) - earlier.fit.curve.vol(k[worst], later.T)
        rows.append(
            {
                "earlier": earlier.label,
                "later": later.label,
                "gap": gaps[worst],
                "k": k[worst],
                "vol_points": float(vol_gap) * 100,
                "fit_error": np.hypot(earlier.fit.rmse, later.fit.rmse) * 100,
            }
        )
    return pd.DataFrame(rows)

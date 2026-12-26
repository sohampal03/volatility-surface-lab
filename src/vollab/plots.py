"""Static charts for the README and the notebook. Needs the ``report`` extra (matplotlib)."""

from collections.abc import Callable

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure

from vollab.report import Report

# The colours of the terminal, so the README and the website look like one project.
AMBER, BLUE = "#f0a020", "#5a9fe0"
GAIN, LOSS = "#4cc38a", "#e5484d"
BACKGROUND, INK, MUTED, GRID = "#161617", "#ededed", "#a1a1a6", "#2b2b2d"
AMBERS = LinearSegmentedColormap.from_list("ambers", ["#3a2a10", "#f0a020"])
BIN_WIDTH = 2  # vol points


def _axes(title: str, x_title: str, y_title: str) -> tuple[Figure, plt.Axes]:
    """Return an empty chart in the project's style."""
    figure, axes = plt.subplots(figsize=(8, 4.5), layout="constrained", facecolor=BACKGROUND)
    axes.set_facecolor(BACKGROUND)
    axes.set_title(title, loc="left", color=INK, fontsize=13)
    axes.set_xlabel(x_title, color=MUTED)
    axes.set_ylabel(y_title, color=MUTED)
    axes.tick_params(colors=MUTED, length=0)
    axes.grid(axis="y", color=GRID)
    axes.set_axisbelow(True)
    for side in ("top", "right", "left"):
        axes.spines[side].set_visible(False)
    axes.spines["bottom"].set_color(GRID)
    return figure, axes


def surface(report: Report) -> Figure:
    """Draw the fitted surface, only between each expiry's first and last quoted strike."""
    k = np.array([np.linspace(*s.k_range, 60) for s in report.slices])
    days = np.array([np.full(60, s.T * 365) for s in report.slices])
    vol = np.array([s.fit.curve.vol(row, s.T) for s, row in zip(report.slices, k, strict=True)])
    figure = plt.figure(figsize=(8, 6), layout="constrained", facecolor=BACKGROUND)
    axes = figure.add_subplot(projection="3d", facecolor=BACKGROUND)
    axes.plot_surface(k, days, vol * 100, cmap=AMBERS, rcount=60, ccount=60, linewidth=0)
    axes.set_title("S&P 500 implied volatility surface", loc="left", color=INK, fontsize=13)
    axes.set_xlabel("k = ln(strike / forward)", color=MUTED)
    axes.set_ylabel("Days to expiry", color=MUTED)
    axes.set_zlabel("Implied vol (%)", color=MUTED)
    axes.tick_params(colors=MUTED)
    for axis in (axes.xaxis, axes.yaxis, axes.zaxis):
        axis.set_pane_color(BACKGROUND)
        axis.line.set_color(GRID)
        axis._axinfo["grid"]["color"] = GRID
    axes.view_init(elev=24, azim=40)
    axes.set_box_aspect((1.3, 1.1, 0.8), zoom=0.95)
    return figure


def smile(report: Report) -> Figure:
    """Draw the best-covered smile with its SVI curve."""
    s = max(report.slices, key=lambda item: len(item.points))
    figure, axes = _axes(f"Smile and SVI fit, {s.label}", "k = ln(strike / forward)", "Vol (%)")
    k = np.linspace(*s.k_range, 200)
    axes.scatter(s.points["k"], s.points["iv_mid"] * 100, s=16, color=BLUE, label="Market mid")
    axes.plot(k, s.fit.curve.vol(k, s.T) * 100, color=AMBER, lw=2, label="SVI curve")
    axes.axvline(0, color=MUTED, lw=1, ls=":")
    axes.legend(frameon=False, labelcolor=INK)
    return figure


def premium_history(report: Report) -> Figure:
    """Draw VIX against the vol that followed."""
    figure, axes = _axes("What was charged, and what happened", "", "Volatility (%)")
    months = report.months
    axes.plot(months["date"], months["realised"] * 100, color=BLUE, lw=1.2, label="What happened")
    axes.plot(
        months["date"], months["implied"] * 100, color=AMBER, lw=1.2, label="VIX, one month before"
    )
    axes.legend(frameon=False, labelcolor=INK)
    return figure


def premium_histogram(report: Report) -> Figure:
    """Draw the distribution of the monthly premium."""
    figure, axes = _axes(
        "Many small gains, a few huge losses",
        "VIX minus what happened (vol points)",
        "Number of months",
    )
    points = report.months["premium"] * 100
    edges = np.arange(
        np.floor(points.min() / BIN_WIDTH) * BIN_WIDTH, points.max() + BIN_WIDTH, BIN_WIDTH
    )
    counts, _ = np.histogram(points, edges)
    centres = edges[:-1] + BIN_WIDTH / 2
    for label, colour, side in [
        ("Sellers lost", LOSS, centres < 0),
        ("Sellers won", GAIN, centres > 0),
    ]:
        axes.bar(centres[side], counts[side], width=BIN_WIDTH * 0.88, color=colour, label=label)
    axes.legend(frameon=False, labelcolor=INK)
    return figure


def proof(report: Report) -> Figure:
    """Draw simulated hedged P&L against the gamma-theta formula."""
    figure, axes = _axes(
        "Hedged straddle sold at 20% vol: simulation against formula",
        "Vol that then happened (%)",
        "Average profit (index = 100)",
    )
    table = report.proof
    axes.plot(table["realised"] * 100, table["formula"], color=AMBER, lw=2, label="Formula")
    axes.scatter(
        table["realised"] * 100, table["simulated"], s=45, color=BLUE, zorder=3, label="Simulation"
    )
    axes.axhline(0, color=MUTED, lw=1)
    axes.legend(frameon=False, labelcolor=INK)
    return figure


def break_even(report: Report) -> Figure:
    """Draw the average backtest profit against the assumed option vol."""
    figure, axes = _axes(
        "The backtest profit depends on one assumption",
        "Vol we sold at, as a fraction of VIX",
        "Average trade (% of index)",
    )
    table = report.by_multiplier
    axes.plot(table["multiplier"], table["mean"] * 100, color=AMBER, lw=2, marker="o")
    axes.axhline(0, color=MUTED, lw=1)
    if not np.isnan(report.atm_to_vix):
        axes.axvline(report.atm_to_vix, color=BLUE, lw=2, ls="--")
        axes.annotate(
            f" Measured on {report.data.snapshot['quote_ts']:%d %b %Y}: {report.atm_to_vix:.2f}",
            (report.atm_to_vix, table["mean"].max() * 90),
            color=INK,
        )
    return figure


FIGURES: dict[str, Callable[[Report], Figure]] = {
    "surface": surface,
    "smile": smile,
    "premium_history": premium_history,
    "premium_histogram": premium_histogram,
    "proof": proof,
    "break_even": break_even,
}

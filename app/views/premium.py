"""VRP: is implied volatility usually higher than what then happens?"""

import numpy as np
import pandas as pd
import streamlit as st
from common import explain, load_once, position_value
from theme import (
    GAIN,
    LOSS,
    MUTED,
    add_line,
    figures,
    lead,
    new_chart,
    notice,
    panel,
    partner,
    show,
    table,
)

from vollab.config import load_config
from vollab.realized import TRADING_DAYS
from vollab.vrp import premium_table, separate_windows, summarise, worst_in_period

BIN_WIDTH = 2  # vol points
EPISODES = {
    "Financial crisis, 2008": ("2008-08-01", "2008-12-31"),
    "Short-vol crash, February 2018": ("2018-01-01", "2018-02-28"),
    "Covid, March 2020": ("2020-02-01", "2020-03-31"),
    "Yen carry unwind, August 2024": ("2024-07-01", "2024-08-31"),
}

history = load_once().history
vix, index = (history.get(t, pd.DataFrame()) for t in ("^VIX", "^GSPC"))
if vix.empty or index.empty:
    notice("The VIX or S&P 500 history is not available. Restart the site to try again", "bad")
    st.stop()

window = load_config()["risk_premium"]["window"]
all_days = premium_table(vix, index, window)
first_year, last_year = all_days["date"].iloc[0].year, all_days["date"].iloc[-1].year

main, side = st.columns([7, 3])
with main:
    start, end = st.slider("Years", first_year, last_year, (first_year, last_year), key="vrp_years")
    every_day = all_days[all_days["date"].dt.year.between(start, end)].reset_index(drop=True)
    months = separate_windows(every_day, window)
    stats = summarise(months["premium"])
    variance_stats = summarise(months["variance_premium"])

    with panel(
        "The premium, VIX minus what happened",
        f"{stats['count']} separate {window}-day windows, {months['date'].iloc[0]:%b %Y} to "
        f"{months['end'].iloc[-1]:%b %Y}",
    ):
        figures(
            [
                (
                    "Average",
                    f"{stats['mean'] * 100:+.1f}",
                    f"vol points, standard error {stats['standard_error'] * 100:.1f}",
                    "key",
                ),
                ("Median", f"{stats['median'] * 100:+.1f}", "vol points"),
                ("Months sellers won", f"{stats['share_positive']:.0%}"),
                ("Worst month", f"{stats['worst'] * 100:+.1f}", "vol points", "loss"),
            ]
        )
        lines = new_chart("", "Volatility (%)")
        add_line(
            lines,
            months["date"],
            months["realised"] * 100,
            "What happened",
            partner(),
            ".1f",
            width=1.5,
        )
        add_line(
            lines,
            months["date"],
            months["implied"] * 100,
            "VIX, one month before",
            lead(),
            ".1f",
            width=1.5,
        )
        show(lines, "vrp_lines")

    left, right = st.columns([3, 2])
    with left, panel("Many small gains, a few huge losses", "Months by size of premium"):
        points = months["premium"] * 100
        edges = np.arange(
            np.floor(points.min() / BIN_WIDTH) * BIN_WIDTH, points.max() + BIN_WIDTH, BIN_WIDTH
        )
        counts, _ = np.histogram(points, edges)
        centres = edges[:-1] + BIN_WIDTH / 2
        bars = new_chart("VIX minus what happened (vol points)", "Months", 280)
        for name, colour, side_mask in [
            ("Sellers lost", LOSS, centres < 0),
            ("Sellers won", GAIN, centres > 0),
        ]:
            bars.add_bar(
                x=centres[side_mask],
                y=counts[side_mask],
                name=name,
                marker={"color": colour, "line": {"width": 0}},
                customdata=np.column_stack([edges[:-1][side_mask], edges[1:][side_mask]]),
                hovertemplate="%{customdata[0]:.0f} to %{customdata[1]:.0f} points: %{y} months"
                "<extra></extra>",
            )
        bars.update_layout(barmode="overlay", bargap=0.1, hovermode="closest")
        bars.add_vline(x=0, line={"color": MUTED, "width": 1})
        show(bars, "vrp_bars")
    with right, panel("When it went wrong", "Worst day to sell vol"):
        rows = []
        for name, (from_day, to_day) in EPISODES.items():
            worst = worst_in_period(all_days, from_day, to_day)
            if worst is not None:
                rows.append(
                    {
                        "Episode": name,
                        "VIX": f"{worst['implied'] * 100:.1f}",
                        "After": f"{worst['realised'] * 100:.1f}",
                        "Premium": f"{worst['premium'] * 100:+.1f}",
                    }
                )
        table(pd.DataFrame(rows))

    with st.expander("The ten worst separate months"):
        ten = months.nsmallest(10, "premium")
        table(
            pd.DataFrame(
                {
                    "From": ten["date"].dt.strftime("%d %b %Y"),
                    "To": ten["end"].dt.strftime("%d %b %Y"),
                    "VIX": (ten["implied"] * 100).map("{:.1f}".format),
                    "What happened": (ten["realised"] * 100).map("{:.1f}".format),
                    "Premium (vol pts)": (ten["premium"] * 100).map("{:+.1f}".format),
                }
            )
        )
    with st.expander("Why not use every day as a data point?"):
        daily = summarise(every_day["premium"])
        by_start = [
            summarise(separate_windows(every_day, window, first)["premium"])
            for first in range(window)
        ]
        averages = [s["mean"] * 100 for s in by_start]
        worsts = [s["worst"] * 100 for s in by_start]
        st.markdown(
            f"All {daily['count']:,} days give an average of {daily['mean'] * 100:+.1f}. But "
            f"windows that start one day apart share {window - 1} of their {window} days, so their "
            "results are nearly copies: the correlation from one day to the next is "
            f"{every_day['premium'].autocorr(1):.2f}. Counting them as independent would make us "
            "far too confident.\n\n"
            f"Across all {window} possible starting days, the average premium stays between "
            f"{min(averages):+.1f} and {max(averages):+.1f} vol points. The worst month depends on "
            f"the starting day a lot: from {min(worsts):+.1f} to {max(worsts):+.1f}. Rare losses "
            "are hard to measure, even with decades of data."
        )

with side:
    value = position_value()
    if value:
        recent = np.log(index["close"]).diff().tail(window)
        lately = float(np.sqrt(TRADING_DAYS / window * (recent**2).sum()))
        with panel("My position", "Its vol against the last month"):
            figures(
                [
                    ("Vol in my option", f"{value['vol']:.1%}"),
                    (f"Last {window} days", f"{lately:.1%}", "realised"),
                ]
            )
            st.caption(
                "The past month is not a forecast. It only shows what my option would need to "
                "stay below, or rise above, if nothing changed."
            )
    explain(
        "VRP",
        (
            "How to read it",
            "VIX is the volatility the market charges for the next month. A month later we know "
            "what really happened. The difference is the **variance risk premium**: what option "
            "sellers earn for taking the risk of a crash.\n\n"
            "Most of the time the market charged more than it needed to. In a crisis the realised "
            "line jumps far above, because VIX was read **before** the crash.\n\n"
            f"In this period the worst month cost **{abs(stats['worst'] / stats['mean']):.0f} "
            "average months** of premium in vol terms, and "
            f"**{abs(variance_stats['worst'] / variance_stats['mean']):.0f}** in variance terms. "
            "Variance is vol squared, so it punishes large moves much harder.",
        ),
        (
            "Formula",
            "$$RV = \\sqrt{\\tfrac{252}{21}\\sum_{i=1}^{21} r_{t+i}^2}$$\n\n"
            "$$\\text{Premium} = VIX_t - RV$$\n\nThis is not a trading result. VIX itself cannot "
            "be bought or sold, and there are no trading costs here. `HEDGE` tests an actual "
            "option-selling strategy.",
        ),
    )

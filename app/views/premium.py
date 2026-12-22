"""Page 6: is implied volatility usually higher than what then happens?"""

import numpy as np
import pandas as pd
import streamlit as st
from common import BLUE, MUTED, ORANGE, add_line, load_once, new_chart

from vollab.config import load_config
from vollab.vrp import premium_table, separate_windows, summarise, worst_in_period

BIN_WIDTH = 2  # vol points
EPISODES = {
    "Financial crisis, 2008": ("2008-08-01", "2008-12-31"),
    "Short-vol crash, February 2018": ("2018-01-01", "2018-02-28"),
    "Covid, March 2020": ("2020-02-01", "2020-03-31"),
    "Yen carry unwind, August 2024": ("2024-07-01", "2024-08-31"),
}

st.title("Step 6: is fear overpriced?")
st.write(
    "VIX is the volatility the market charges for the next month. A month later we know what "
    "really happened. The difference is the **variance risk premium**: what option sellers earn "
    "for taking the risk of a crash."
)

history = load_once().history
vix, index = (history.get(t, pd.DataFrame()) for t in ("^VIX", "^GSPC"))
if vix.empty or index.empty:
    st.error("The VIX or S&P 500 history is not available. Restart the site to try again.")
    st.stop()

window = load_config()["risk_premium"]["window"]
every_day = premium_table(vix, index, window)
months = separate_windows(every_day, window)
stats, variance_stats = summarise(months["premium"]), summarise(months["variance_premium"])

average_col, share_col, worst_col = st.columns(3)
average_col.metric("Average premium (vol points)", f"{stats['mean'] * 100:+.1f}")
share_col.metric("Months when sellers won", f"{stats['share_positive']:.0%}")
worst_col.metric("Worst month (vol points)", f"{stats['worst'] * 100:+.1f}")
st.caption(
    f"{stats['count']} separate {window}-trading-day windows, from {months['date'].iloc[0]:%b %Y} "
    f"to {months['end'].iloc[-1]:%b %Y}. The average has a standard error of about "
    f"{stats['standard_error'] * 100:.1f} vol points. The median is {stats['median'] * 100:+.1f}."
)

st.header("What was charged, and what happened")
lines = new_chart("", "Volatility (%)")
add_line(lines, months["date"], months["realised"] * 100, "What happened", ORANGE, ".1f")
add_line(lines, months["date"], months["implied"] * 100, "VIX, one month before", BLUE, ".1f")
st.plotly_chart(lines, width="stretch")
st.markdown(
    "**How to read it.** Most of the time blue is above orange: the market charged more than it "
    "needed to. In a crisis orange jumps far above blue, because VIX was read **before** the "
    "crash."
)

st.header("Many small gains, a few huge losses")
points = months["premium"] * 100
edges = np.arange(
    np.floor(points.min() / BIN_WIDTH) * BIN_WIDTH, points.max() + BIN_WIDTH, BIN_WIDTH
)
counts, _ = np.histogram(points, edges)
centres = edges[:-1] + BIN_WIDTH / 2
bars = new_chart("Premium: VIX minus what happened (vol points)", "Number of months")
for name, colour, side in [
    ("Sellers lost", ORANGE, centres < 0),
    ("Sellers won", BLUE, centres > 0),
]:
    bars.add_bar(
        x=centres[side],
        y=counts[side],
        name=name,
        marker={"color": colour},
        customdata=np.column_stack([edges[:-1][side], edges[1:][side]]),
        hovertemplate="%{customdata[0]:.0f} to %{customdata[1]:.0f} points: %{y} months"
        "<extra></extra>",
    )
bars.update_layout(barmode="overlay", bargap=0.1, hovermode="closest")
bars.add_vline(x=0, line={"color": MUTED, "width": 1})
st.plotly_chart(bars, width="stretch")
st.markdown(
    f"The worst month cost as much as **{abs(stats['worst'] / stats['mean']):.0f} average months** "
    f"of premium in vol terms, and **{abs(variance_stats['worst'] / variance_stats['mean']):.0f}** "
    "in variance terms. Variance is vol squared, so it punishes large moves much harder. This is "
    "why the premium exists: it is payment for losses that arrive rarely and all at once."
)

st.header("When it went wrong")
rows = []
for name, (start, end) in EPISODES.items():
    worst = worst_in_period(every_day, start, end)
    if worst is not None:
        rows.append(
            {
                "Episode": name,
                "VIX read on": f"{worst['date']:%d %b %Y}",
                "VIX": f"{worst['implied'] * 100:.1f}",
                "What happened": f"{worst['realised'] * 100:.1f}",
                "Premium (vol pts)": f"{worst['premium'] * 100:+.1f}",
            }
        )
st.dataframe(pd.DataFrame(rows), hide_index=True)
st.caption("For each episode, the worst possible day to have sold one-month volatility.")

with st.expander("The ten worst separate months"):
    ten = months.nsmallest(10, "premium")
    st.dataframe(
        pd.DataFrame(
            {
                "From": ten["date"].dt.strftime("%d %b %Y"),
                "To": ten["end"].dt.strftime("%d %b %Y"),
                "VIX": (ten["implied"] * 100).map("{:.1f}".format),
                "What happened": (ten["realised"] * 100).map("{:.1f}".format),
                "Premium (vol pts)": (ten["premium"] * 100).map("{:+.1f}".format),
            }
        ),
        hide_index=True,
    )

with st.expander("Why not use every day as a data point?"):
    daily = summarise(every_day["premium"])
    by_start = [
        summarise(separate_windows(every_day, window, start)["premium"]) for start in range(window)
    ]
    averages = [s["mean"] * 100 for s in by_start]
    worsts = [s["worst"] * 100 for s in by_start]
    st.markdown(
        f"Using all {daily['count']:,} days gives almost the same average "
        f"({daily['mean'] * 100:+.1f}). But windows that start one day apart share {window - 1} of "
        f"their {window} days, so their results are nearly copies: the correlation from one day to "
        f"the next is {every_day['premium'].autocorr(1):.2f}. Counting them as independent would "
        "make us far too confident.\n\n"
        f"The average barely depends on which day we start counting. Across all {window} possible "
        f"starting days, the average premium stays between {min(averages):+.1f} and "
        f"{max(averages):+.1f} vol points. The worst month depends on it a lot: from "
        f"{min(worsts):+.1f} to {max(worsts):+.1f}. Rare losses are hard to measure, even with "
        "decades of data."
    )

st.caption(
    "This is not a trading result. VIX itself cannot be bought or sold, and there are no trading "
    "costs here. Step 7 tests an actual option-selling strategy."
)

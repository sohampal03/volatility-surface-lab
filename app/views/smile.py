"""Page 3: from raw quotes to a volatility smile."""

import numpy as np
import pandas as pd
import streamlit as st
from common import (
    BLUE,
    MUTED,
    ORANGE,
    add_line,
    analysis_once,
    expiry_labels,
    load_once,
    mark,
    new_chart,
    stop_without_data,
)

from vollab.config import load_config

st.title("Step 3: what volatility does each price imply?")
st.write(
    "Each option price is run backwards through the Black-76 model to find its volatility. If "
    "the model were exactly right, every strike would give the same number. They do not, and "
    "the pattern they make is called the **volatility smile**."
)
stop_without_data()
snapshot, result = load_once().snapshot, analysis_once()
forwards = result.forwards.assign(label=expiry_labels(result.forwards))

points_per_smile = expiry_labels(result.points).value_counts()
best_covered = forwards["label"].map(points_per_smile).fillna(0).argmax()
label = st.selectbox("Expiry", forwards["label"], index=int(best_covered))
fit = forwards[forwards["label"] == label].iloc[0]
points = result.points[expiry_labels(result.points) == label]
quotes = result.quotes[expiry_labels(result.quotes) == label]

if fit["note"]:
    st.warning(f"Check for this expiry: {fit['note']}.")
if points.empty:
    st.error("No smile could be built for this expiry.")
    st.stop()

st.header("The smile")
nearest = points.loc[points["k"].abs().idxmin()]
forward_col, vol_col = st.columns(2)
forward_col.metric("Forward price", f"{fit['F']:,.1f}")
vol_col.metric("Implied vol nearest the forward", f"{nearest['iv_mid']:.1%}")

smile = new_chart("Strike", "Implied volatility (%)")
for option_type, name, colour in [("P", "Puts", ORANGE), ("C", "Calls", BLUE)]:
    side = points[points["opt_type"] == option_type]
    smile.add_scatter(
        x=side["strike"],
        y=side["iv_mid"] * 100,
        name=name,
        mode="markers",
        marker={"color": colour, "size": 6},
        error_y={
            "type": "data",
            "symmetric": False,
            "array": (side["iv_ask"] - side["iv_mid"]) * 100,
            "arrayminus": (side["iv_mid"] - side["iv_bid"]) * 100,
            "color": colour,
            "thickness": 1,
            "width": 0,
        },
        hovertemplate="%{y:.1f}%",
    )
mark(smile, fit["F"], f"Forward {fit['F']:,.0f}")
smile.update_xaxes(tickformat=",.0f")
st.plotly_chart(smile, width="stretch")
st.markdown(
    "**How to read it.** Each dot is one option, and its vertical bar runs from the bid to the "
    "ask. Low strikes have higher volatility because investors pay extra for puts that protect "
    "against a crash. We use puts below the forward and calls above it, because "
    "out-of-the-money prices are all time value."
)

st.header("Where the forward price comes from")
st.markdown(
    "Put-call parity says **C - P = DF x (F - K)**. So if we plot C - P against the strike K, we "
    "should get a straight line. It crosses zero at the forward price F, and its slope is "
    "minus the discount factor DF."
)
pairs = quotes.pivot(index="strike", columns="opt_type", values="mid").dropna()
pairs = pairs[np.abs(pairs.index / fit["F"] - 1) <= load_config()["forward"]["window"]]
parity = new_chart("Strike", "Call price minus put price", height=340)
parity.add_scatter(
    x=pairs.index,
    y=pairs["C"] - pairs["P"],
    name="Market",
    mode="markers",
    marker={"color": BLUE, "size": 8},
    hovertemplate="%{y:,.1f}",
)
fitted = fit["DF"] * (fit["F"] - pairs.index)
add_line(parity, pairs.index, fitted, "Fitted line", ORANGE, ",.1f")
parity.add_hline(y=0, line={"color": MUTED, "width": 1})
mark(parity, fit["F"], f"Forward {fit['F']:,.0f}")
parity.update_xaxes(tickformat=",.0f")
st.plotly_chart(parity, width="stretch")

rate_col, treasury_col = st.columns(2)
rate_col.metric(
    "Interest rate implied by options", f"{fit['rate']:.2%} ± {2 * fit['rate_error']:.2%}"
)
treasury_col.metric("Treasury rate", f"{fit['treasury']:.2%}")
st.caption(
    f"Fitted on {fit['pairs']} call-put pairs. The largest miss is "
    f"{fit['worst_residual']:.2f} index points. The ± is two standard errors. It is wide for "
    "short expiries, because a few days of interest is tiny compared with the bid-ask spread. "
    "The forward is much less affected, because it is simply where the line crosses zero."
)

with st.expander("All expiries"):
    st.dataframe(
        pd.DataFrame(
            {
                "Expiry": forwards["label"],
                "Forward": forwards["F"].map("{:,.1f}".format),
                "Implied rate": forwards["rate"].map("{:.2%}".format),
                "Treasury": forwards["treasury"].map("{:.2%}".format),
                "Pairs": forwards["pairs"],
                "Check": forwards["note"].replace("", "OK"),
            }
        ),
        hide_index=True,
    )

with st.expander("Which quotes were removed, and why"):
    st.write(f"{len(result.points):,} of {len(load_once().options):,} quotes are used in smiles.")
    st.dataframe(
        pd.DataFrame(result.removed.items(), columns=["Reason", "Quotes removed"]),
        hide_index=True,
    )

with st.expander("Compared with Yahoo's own implied volatility"):
    gap = (points["yahoo_iv"] - points["iv_mid"]) * 100
    by_type = gap.groupby(points["opt_type"]).median()
    st.write(
        "We never use Yahoo's number as an input. For this expiry, the median gap (Yahoo minus "
        f"ours) is {by_type.get('P', np.nan):+.1f} vol points for puts and "
        f"{by_type.get('C', np.nan):+.1f} for calls. Yahoo does not publish its method. When "
        "puts and calls are off in opposite directions, a different forward price is a likely "
        "cause."
    )

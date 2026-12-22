"""Page 5: the numbers a volatility trader quotes."""

import numpy as np
import pandas as pd
import streamlit as st
from common import (
    BLUE,
    INK,
    ORANGE,
    add_line,
    analysis_once,
    expiry_labels,
    load_once,
    new_chart,
    stop_without_data,
    surface_once,
)

from vollab.metrics import constant_maturity_vol, whole_smile_vol
from vollab.surface import measures_report, one_per_date


def points_text(value: float) -> str:
    """Show a vol difference in vol points."""
    return "Not quoted" if np.isnan(value) else f"{value * 100:+.1f}"


st.title("Step 5: how a trader sums it up")
st.write(
    "A desk does not discuss hundreds of prices. It describes each smile with three numbers: "
    "its **level**, its **tilt** and its **curvature**."
)
stop_without_data()
slices = one_per_date(surface_once(False)[0])
if not slices:
    st.error("No curve could be fitted, so there is nothing to summarise.")
    st.stop()
report = measures_report(slices)

near_a_month = int((report["days"] - 30).abs().argmin())
label = st.selectbox("Expiry", report["label"], index=near_a_month)
position = int(report.index[report["label"] == label][0])
row, chosen = report.loc[position], slices[position]

level_col, tilt_col, curve_col = st.columns(3)
level_col.metric("Level: at-the-money vol", f"{row['atm_vol']:.1%}")
tilt_col.metric("Tilt: risk reversal", points_text(row["rr25"]))
curve_col.metric("Curvature: butterfly", points_text(row["bf25"]))

k = np.linspace(1.6 * np.nan_to_num(row["k_put"], nan=chosen.k_range[0]), chosen.k_range[1], 201)
smile = new_chart("Log-moneyness k = ln(K/F)", "Implied volatility (%)")
add_line(smile, k, chosen.fit.curve.vol(k, chosen.T) * 100, "Fitted smile", BLUE, ".2f")
markers = pd.DataFrame(
    {
        "k": [row["k_put"], 0, row["k_call"]],
        "name": ["25-delta put", "At the money", "25-delta call"],
    }
).dropna()
smile.add_scatter(
    x=markers["k"],
    y=chosen.fit.curve.vol(markers["k"], chosen.T) * 100,
    text=markers["name"],
    name="Quoted by the desk",
    mode="markers+text",
    textposition="top right",
    textfont={"color": INK},
    marker={"color": ORANGE, "size": 11},
    hovertemplate="%{text}: %{y:.2f}%<extra></extra>",
)
st.plotly_chart(smile, width="stretch")
st.markdown(
    """
- **At-the-money vol** is the vol where the strike equals the forward.
- **Risk reversal** = vol of the 25-delta call minus vol of the 25-delta put. It is negative here
  when protection against a fall costs more than the chance of a rise.
- **Butterfly** = average of those two vols minus the at-the-money vol. It is higher when big moves
  in either direction are expensive.

A 25-delta call gains about 0.25 points when the forward rises 1 point, and a 25-delta put gains
about 0.25 when it falls 1 point (before discounting). Using delta
instead of a fixed strike makes a one-month smile comparable with a one-year smile.
"""
)

st.header("Vol across time")
term = new_chart("Days to expiry", "At-the-money vol (%)", height=360)
term.add_scatter(
    x=report["days"],
    y=report["atm_vol"] * 100,
    name="At-the-money vol",
    mode="lines+markers",
    line={"color": BLUE, "width": 2},
    marker={"size": 8},
    hovertemplate="%{y:.1f}%",
)
st.plotly_chart(term, width="stretch")
upward = report["atm_vol"].iloc[-1] > report["atm_vol"].iloc[0]
st.markdown(
    "This is the **term structure**. Today it slopes **up**: longer options carry higher "
    "vol. That is the usual shape in calm markets."
    if upward
    else "This is the **term structure**. Today it slopes **down**: the market is more worried "
    "about the near future than later. That is typical of stressed markets."
)

fixed = {n: constant_maturity_vol(n, report["T"], report["atm_vol"]) for n in (30, 60, 90)}
for column, (days, vol) in zip(st.columns(3), fixed.items(), strict=True):
    column.metric(f"{days}-day vol", "Not quoted" if np.isnan(vol) else f"{vol:.1%}")
st.caption(
    "Listed expiries get one day shorter every day. To compare like with like, we interpolate "
    "to a fixed number of days. We interpolate total variance, because variance adds up over "
    "time and vol does not."
)

st.header("Our 30-day vol against VIX")
all_points = analysis_once().points
point_labels = expiry_labels(all_points)
whole = []
for item in slices:
    quotes = all_points[point_labels == item.label].sort_values("strike")
    whole.append(whole_smile_vol(quotes["strike"], quotes["mid"], quotes["DF"].iloc[0], item.T))
whole_30 = constant_maturity_vol(30, report["T"], whole)

vix = load_once().history.get("^VIX", pd.DataFrame())
atm_col, whole_col, vix_col = st.columns(3)
atm_col.metric("At the money, 30 days", "Not quoted" if np.isnan(fixed[30]) else f"{fixed[30]:.1%}")
whole_col.metric("Whole smile, 30 days", "Not quoted" if np.isnan(whole_30) else f"{whole_30:.1%}")
if vix.empty:
    vix_col.metric("VIX", "Not available")
else:
    vix_day = vix["date"].iloc[-1]
    vix_col.metric(f"VIX close, {vix_day:%d %b}", f"{vix['close'].iloc[-1]:.1f}")
    quote_day = load_once().snapshot["quote_ts"].tz_convert("America/New_York").date()
    if vix_day.date() != quote_day:
        st.info(f"The option prices are from {quote_day:%d %b}, so the days do not match.")
st.markdown(
    "Our 30-day vol uses only the at-the-money point. VIX adds up **every** out-of-the-money "
    "option, and gives low strikes the most weight. Those are the expensive crash puts, so VIX "
    "is usually higher. The middle number applies VIX's idea to our own cleaned quotes. The closer "
    "it is to VIX, the more of the gap is explained by the smile."
)

with st.expander("Every expiry"):
    st.dataframe(
        pd.DataFrame(
            {
                "Expiry": report["label"],
                "Days": report["days"].round().astype(int),
                "At-the-money vol": report["atm_vol"].map("{:.1%}".format),
                "Risk reversal (vol pts)": report["rr25"].map(points_text),
                "Butterfly (vol pts)": report["bf25"].map(points_text),
                "Vol change per 1% higher strike (vol pts)": report["skew_slope"].map(
                    "{:+.2f}".format
                ),
            }
        ),
        hide_index=True,
    )
    st.caption("Where SPX and SPXW share a date, the one with more quotes is shown.")

"""Page 4: fitted curves, arbitrage checks and the 3D surface."""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from common import (
    BLUE,
    MUTED,
    ORANGE,
    add_line,
    blue_shades,
    mark,
    new_chart,
    stop_without_data,
    surface_once,
)

from vollab.arbitrage import density
from vollab.surface import calendar_report

st.title("Step 4: one consistent surface")
st.write(
    "Step 3 gave separate dots. A trader needs a smooth curve, to price strikes nobody quotes. "
    "We fit one **SVI curve** per expiry, then check that the curves do not promise free money."
)
stop_without_data()

repair = st.toggle(
    "Remove butterfly arbitrage from the fits",
    help="Off: the plain best fit, with any problems shown. On: the fit is also punished "
    "wherever it implies a negative probability.",
)
slices, skipped = surface_once(repair)
if skipped:
    st.warning(f"Too few quotes to fit: {', '.join(skipped)}.")
if not slices:
    st.error("No curve could be fitted.")
    st.stop()

by_label = {s.label: s for s in slices}
best_covered = int(np.argmax([len(s.points) for s in slices]))
chosen = by_label[st.selectbox("Expiry", list(by_label), index=best_covered)]
curve, points = chosen.fit.curve, chosen.points
low, high = chosen.k_range

st.header("The fitted curve")
error_col, inside_col = st.columns(2)
error_col.metric("Typical miss (vol points)", f"{chosen.fit.rmse * 100:.2f}")
inside_col.metric("Quotes with the curve inside bid-ask", f"{chosen.fit.inside_spread:.0%}")
if not chosen.fit.converged:
    st.warning("The search for this curve did not fully converge.")

fitted = new_chart("Log-moneyness k = ln(K/F)", "Implied volatility (%)")
fitted.add_scatter(
    x=points["k"],
    y=points["iv_mid"] * 100,
    name="Market mid",
    mode="markers",
    marker={"color": BLUE, "size": 6},
    hovertemplate="%{y:.2f}%",
)
inside = np.linspace(low, high, 201)
beyond = np.linspace(high, high + 0.4 * (high - low), 81)
add_line(fitted, inside, curve.vol(inside, chosen.T) * 100, "SVI curve", ORANGE, ".2f")
fitted.add_scatter(
    x=beyond,
    y=curve.vol(beyond, chosen.T) * 100,
    name="Beyond the quotes (a guess)",
    mode="lines",
    line={"color": ORANGE, "width": 2, "dash": "dot"},
    hovertemplate="%{y:.2f}%",
)
mark(fitted, 0, "Forward")
st.plotly_chart(fitted, width="stretch")
st.caption(
    f"SVI: w(k) = a + b [ρ(k - m) + √((k - m)² + σ²)], where w = vol² x T. Here a = {curve.a:.4f}, "
    f"b = {curve.b:.4f}, ρ = {curve.rho:.2f}, m = {curve.m:.3f}, σ = {curve.sigma:.3f}. "
    "Quotes with tight spreads count for more."
)

st.header("Check 1: no negative probabilities")
st.write(
    "A smile contains a probability distribution for where the index will finish. If the curve "
    "is badly shaped, some probabilities turn negative. That is **butterfly arbitrage**."
)
wide = np.linspace(low - 0.1, high + 0.5 * (high - low), 601)
probability = new_chart("Log-moneyness k = ln(K/F)", "Probability density", height=340)
add_line(probability, wide, density(curve, wide), "Density", BLUE, ".3f")
probability.add_hline(y=0, line={"color": MUTED, "width": 1})
mark(probability, high, "Highest quoted strike")
st.plotly_chart(probability, width="stretch")
if chosen.worst_g_inside < 0:
    st.error("Butterfly arbitrage inside the quoted strikes.")
elif chosen.worst_g_anywhere < 0:
    st.warning(
        "No arbitrage where there are quotes, but the curve fails beyond the highest strike "
        "(it can be too small to see). Nothing pins it down there. Try the switch at the top."
    )
else:
    st.success("No butterfly arbitrage, inside or beyond the quotes.")

st.header("Check 2: variance builds up with time")
st.write(
    "Total variance (vol² x T) must rise with maturity at every k. So the lines below should "
    "never cross. If they did, a longer option would be too cheap next to a shorter one: "
    "**calendar arbitrage**."
)
# One line per date: where SPX and SPXW share a date, show the one with more quotes.
per_date = {}
for item in slices:
    current = per_date.get(item.expiry)
    if current is None or len(item.points) > len(current.points):
        per_date[item.expiry] = item
shown = list(per_date.values())
calendar = new_chart("Log-moneyness k = ln(K/F)", "Total variance", height=460)
for item, shade in zip(shown, blue_shades(len(shown)), strict=True):
    k = np.linspace(*item.k_range, 101)
    add_line(calendar, k, item.fit.curve.total_variance(k), f"{item.expiry:%d %b %y}", shade, ".4f")
calendar.update_layout(legend={"orientation": "v", "x": 1.02, "y": 1}, hovermode="closest")
st.plotly_chart(calendar, width="stretch")

report = calendar_report(slices)
failing = report[report["gap"] < 0] if len(report) else report
if failing.empty:
    st.success("No calendar arbitrage between any two neighbouring expiries.")
else:
    st.warning(f"{len(failing)} of {len(report)} neighbouring pairs fail this check.")
    st.dataframe(
        pd.DataFrame(
            {
                "Earlier": failing["earlier"],
                "Later": failing["later"],
                "Worst at k": failing["k"].map("{:+.2f}".format),
                "Size (vol points)": failing["vol_points"].map("{:.2f}".format),
                "Fit error (vol points)": failing["fit_error"].map("{:.2f}".format),
            }
        ),
        hide_index=True,
    )
    st.caption(
        "If the size is close to or below the fit error, the failure is probably fitting noise. "
        "This is common when SPX and SPXW expire on the same day, a few hours apart."
    )

st.header("The surface")
k_axis = np.linspace(min(s.k_range[0] for s in shown), max(s.k_range[1] for s in shown), 121)
# Leave a hole wherever an expiry has no quotes, instead of drawing a guess.
heights = [
    np.where(
        (k_axis >= s.k_range[0]) & (k_axis <= s.k_range[1]),
        s.fit.curve.vol(k_axis, s.T) * 100,
        np.nan,
    )
    for s in shown
]
surface = go.Figure(
    go.Surface(
        x=k_axis,
        y=[s.T * 365 for s in shown],
        z=np.array(heights),
        colorscale=[[i / 8, shade] for i, shade in enumerate(blue_shades(9))],
        colorbar={"title": "Vol (%)"},
        hovertemplate="k %{x:.2f}<br>%{y:.0f} days<br>vol %{z:.1f}%<extra></extra>",
    )
)
surface.update_layout(
    height=600,
    margin={"l": 0, "r": 0, "t": 10, "b": 0},
    scene={
        "xaxis": {"title": "k = ln(K/F)"},
        "yaxis": {"title": "Days to expiry"},
        "zaxis": {"title": "Implied vol (%)"},
        "camera": {"eye": {"x": 1.5, "y": 1.5, "z": 0.8}},
    },
)
st.plotly_chart(surface, width="stretch")
st.caption("Drag to rotate. The surface is drawn only where there are quotes.")

with st.expander("Every expiry"):
    st.dataframe(
        pd.DataFrame(
            {
                "Expiry": [s.label for s in slices],
                "Quotes": [len(s.points) for s in slices],
                "Typical miss (vol pts)": [f"{s.fit.rmse * 100:.2f}" for s in slices],
                "Inside bid-ask": [f"{s.fit.inside_spread:.0%}" for s in slices],
                "Butterfly, inside quotes": [
                    "OK" if s.worst_g_inside >= 0 else "Fails" for s in slices
                ],
                "Butterfly, beyond quotes": [
                    "OK" if s.worst_g_anywhere >= 0 else "Fails" for s in slices
                ],
                "Raw quote arbitrages": [sum(s.violations.values()) for s in slices],
            }
        ),
        hide_index=True,
    )
    st.caption(
        "The last column counts trades in the raw quotes that would lock in a profit, buying at "
        "the ask and selling at the bid."
    )

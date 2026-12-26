"""SURF: fitted curves, arbitrage checks and the 3D surface."""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from common import expiry_picker, explain, position_on, stop_without_curves, surface_once
from theme import (
    MONO,
    MUTED,
    RAISED,
    TEXT,
    add_dots,
    add_line,
    add_position,
    figures,
    lead,
    mark,
    new_chart,
    notice,
    panel,
    partner,
    shades,
    show,
    table,
)

from vollab.arbitrage import density
from vollab.surface import calendar_report, one_per_date

stop_without_curves()
main, side = st.columns([7, 3])
with main:
    pick, switch = st.columns(2, vertical_alignment="bottom")
    with switch:
        repair = st.toggle(
            "Remove butterfly arbitrage from the fits",
            help="Off: the plain best fit, with any problems shown. On: the fit is also punished "
            "wherever it implies a negative probability",
        )
    slices, skipped = surface_once(repair)
    by_label = {s.label: s for s in slices}
    best_covered = int(np.argmax([len(s.points) for s in slices]))
    with pick:
        chosen = by_label[expiry_picker(list(by_label), list(by_label)[best_covered])]
    if skipped:
        notice(f"Too few quotes to fit: {', '.join(skipped)}")
    curve, points = chosen.fit.curve, chosen.points
    low, high = chosen.k_range
    shown = one_per_date(slices)
    mine = position_on(chosen.label)

    with panel("The surface", "Drag to rotate. Drawn only where there are quotes"):
        # Each expiry gets its own row of strikes, so the edges follow the real quotes.
        across = np.linspace(0, 1, 60)
        k_grid = np.array([s.k_range[0] + across * np.ptp(s.k_range) for s in shown])
        vols = np.array([s.fit.curve.vol(k, s.T) for s, k in zip(shown, k_grid, strict=True)])
        days = np.array([np.full(across.size, s.T * 365) for s in shown])
        surface = go.Figure(
            go.Surface(
                x=k_grid,
                y=days,
                z=vols * 100,
                colorscale=[[i / 8, shade] for i, shade in enumerate(shades(9))],
                colorbar={"title": "Vol (%)", "thickness": 8, "len": 0.6, "outlinewidth": 0},
                hovertemplate="k %{x:.2f}<br>%{y:.0f} days<br>vol %{z:.1f}%<extra></extra>",
            )
        )
        surface.add_scatter3d(
            x=np.linspace(low, high, 80),
            y=np.full(80, chosen.T * 365),
            z=curve.vol(np.linspace(low, high, 80), chosen.T) * 100 + 0.2,
            mode="lines",
            line={"color": TEXT, "width": 5},
            name=chosen.label,
            hoverinfo="skip",
        )
        labels = []
        if mine:
            height = mine["vol"] * 100
            labels.append(
                {
                    "x": mine["k"],
                    "y": chosen.T * 365,
                    "z": height,
                    "text": f"My position, {mine['vol']:.1%}",
                    "font": {"color": TEXT, "size": 12},
                    "arrowcolor": TEXT,
                    "arrowhead": 2,
                    "ax": -70,
                    "ay": -60,
                }
            )
        axis = {"backgroundcolor": "rgba(0,0,0,0)", "gridcolor": RAISED, "color": MUTED}
        surface.update_layout(
            height=480,
            showlegend=False,
            paper_bgcolor="rgba(0,0,0,0)",
            font={"family": MONO, "size": 11, "color": MUTED},
            margin={"l": 0, "r": 0, "t": 0, "b": 0},
            uirevision="keep the angle",
            scene={
                "xaxis": {"title": "k = ln(K/F)"} | axis,
                "yaxis": {"title": "Days to expiry"} | axis,
                "zaxis": {"title": "Vol (%)"} | axis,
                "annotations": labels,
                "camera": {"eye": {"x": 1.65, "y": 1.45, "z": 0.75}, "center": {"z": -0.18}},
                "aspectratio": {"x": 1.3, "y": 1.2, "z": 0.8},
            },
        )
        show(surface, "surface")

    left, right = st.columns(2)
    with left, panel("The fitted curve", chosen.label):
        fitted = new_chart("k = ln(K/F)", "Implied volatility (%)", 300)
        add_dots(fitted, points["k"], points["iv_mid"] * 100, "Quotes", partner(), ".2f")
        inside = np.linspace(low, high, 201)
        beyond = np.linspace(high, high + 0.4 * (high - low), 81)
        add_line(fitted, inside, curve.vol(inside, chosen.T) * 100, "SVI curve", lead(), ".2f")
        guess = curve.vol(beyond, chosen.T) * 100
        add_line(fitted, beyond, guess, "A guess", lead(), ".2f", dash="dot")
        if mine:
            add_position(fitted, mine["k"], mine["vol"] * 100)
        mark(fitted, 0, "Forward")
        fitted.update_layout(legend={"y": -0.28, "font": {"size": 11}}, margin={"t": 16})
        show(fitted, "fitted")
        figures(
            [
                ("Typical miss", f"{chosen.fit.rmse * 100:.2f}", "vol points"),
                ("Curve inside bid-ask", f"{chosen.fit.inside_spread:.0%}", "of quotes"),
            ]
        )
        if not chosen.fit.converged:
            notice("The search for this curve did not fully converge", "bad")
    with right, panel("Check 1: no negative probabilities", "Butterfly"):
        wide = np.linspace(low - 0.1, high + 0.5 * (high - low), 601)
        probability = new_chart("k = ln(K/F)", "Probability density", 300)
        add_line(probability, wide, density(curve, wide), "Density", lead(), ".3f")
        probability.add_hline(y=0, line={"color": MUTED, "width": 1})
        mark(probability, high, "Highest quote")
        show(probability, "density")
        if chosen.worst_g_inside < 0:
            notice("Butterfly arbitrage inside the quoted strikes", "bad")
        elif chosen.worst_g_anywhere < 0:
            notice(
                "No arbitrage where there are quotes. Beyond the highest strike the curve fails, "
                "often by too little to see. Try the switch at the top"
            )
        else:
            notice("No butterfly arbitrage, inside or beyond the quotes", "good")

    with panel("Check 2: variance builds up with time", "Calendar. The lines must never cross"):
        calendar = new_chart("k = ln(K/F)", "Total variance", 340)
        for item, shade in zip(shown, shades(len(shown)), strict=True):
            k = np.linspace(*item.k_range, 101)
            name = f"{item.expiry:%d %b %y}"
            add_line(calendar, k, item.fit.curve.total_variance(k), name, shade, ".4f")
        calendar.update_layout(
            legend={"orientation": "v", "x": 1.02, "y": 1}, hovermode="closest", margin={"t": 8}
        )
        show(calendar, "calendar")
        report = calendar_report(slices)
        failing = report[report["gap"] < 0] if len(report) else report
        if failing.empty:
            notice("No calendar arbitrage between any two neighbouring expiries", "good")
        else:
            notice(f"{len(failing)} of {len(report)} neighbouring pairs fail this check")
            table(
                pd.DataFrame(
                    {
                        "Earlier": failing["earlier"],
                        "Later": failing["later"],
                        "Worst at k": failing["k"].map("{:+.2f}".format),
                        "Size (vol pts)": failing["vol_points"].map("{:.2f}".format),
                        "Fit error (vol pts)": failing["fit_error"].map("{:.2f}".format),
                    }
                )
            )

    with st.expander("Every expiry"):
        table(
            pd.DataFrame(
                {
                    "Expiry": [s.label for s in slices],
                    "Quotes": [len(s.points) for s in slices],
                    "Typical miss": [f"{s.fit.rmse * 100:.2f}" for s in slices],
                    "Inside bid-ask": [f"{s.fit.inside_spread:.0%}" for s in slices],
                    "Butterfly in quotes": [
                        "OK" if s.worst_g_inside >= 0 else "Fails" for s in slices
                    ],
                    "Butterfly beyond": [
                        "OK" if s.worst_g_anywhere >= 0 else "Fails" for s in slices
                    ],
                    "Raw quote arbitrages": [sum(s.violations.values()) for s in slices],
                }
            )
        )
        st.caption(
            "The last column counts trades in the raw quotes that would lock in a profit, buying "
            "at the ask and selling at the bid."
        )

with side:
    explain(
        "SURF",
        (
            "How to read it",
            "`SMILE` gave separate dots. A trader needs a smooth curve, to price strikes nobody "
            "quotes. We fit one **SVI curve** per expiry, then check that the curves do not "
            "promise free money.\n\n"
            "**Check 1.** A smile contains a probability distribution for where the index will "
            "finish. If the curve is badly shaped, some probabilities turn negative. That is "
            "**butterfly arbitrage**.\n\n"
            "**Check 2.** Total variance must rise with maturity at every $k$. If two lines cross, "
            "a longer option is too cheap next to a shorter one: **calendar arbitrage**. If the "
            "size is close to the fit error, the failure is probably noise. This is common when "
            "SPX and SPXW expire on the same day, a few hours apart.",
        ),
        (
            "Formula",
            "$$w(k) = a + b\\left[\\rho(k-m) + \\sqrt{(k-m)^2 + \\sigma^2}\\right]$$\n\n"
            "where $w = \\text{vol}^2 \\times T$. Quotes with tight spreads count for more.",
        ),
    )
    with panel("Curve settings", chosen.label):
        names = [("a", curve.a), ("b", curve.b), ("ρ", curve.rho), ("m", curve.m)]
        figures([(n, f"{v:.3f}") for n, v in [*names, ("σ", curve.sigma)]])

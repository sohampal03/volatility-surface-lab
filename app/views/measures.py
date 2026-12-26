"""DESK: the numbers a volatility trader quotes."""

import numpy as np
import pandas as pd
import streamlit as st
from common import (
    analysis_once,
    expiry_picker,
    explain,
    load_once,
    position_on,
    stop_without_curves,
    surface_once,
    vol_text,
)
from theme import (
    TEXT,
    add_line,
    add_position,
    figures,
    lead,
    new_chart,
    panel,
    partner,
    show,
    table,
)

from vollab.metrics import constant_maturity_vol
from vollab.surface import measures_report, one_per_date, whole_smile_vols


def points_text(value: float) -> str:
    """Show a vol difference in vol points."""
    return "Not quoted" if np.isnan(value) else f"{value * 100:+.1f}"


stop_without_curves()
slices = one_per_date(surface_once(False)[0])
report = measures_report(slices)
near_a_month = int((report["days"] - 30).abs().argmin())

main, side = st.columns([7, 3])
with main:
    label = expiry_picker(list(report["label"]), report["label"].iloc[near_a_month])
    position = int(report.index[report["label"] == label][0])
    row, chosen = report.loc[position], slices[position]

    with panel("Level, tilt and curvature", label):
        figures(
            [
                ("At-the-money vol", f"{row['atm_vol']:.1%}", "level", "key"),
                ("Risk reversal", points_text(row["rr25"]), "tilt, vol points"),
                ("Butterfly", points_text(row["bf25"]), "curvature, vol points"),
                ("Skew", f"{row['skew_slope']:+.2f}", "vol points per 1% higher strike"),
            ]
        )
        mine = position_on(label)
        start = 1.6 * np.nan_to_num(row["k_put"], nan=chosen.k_range[0])
        if mine:
            start = min(start, 1.1 * mine["k"])
        k = np.linspace(max(start, chosen.k_range[0]), chosen.k_range[1], 201)
        smile = new_chart("k = ln(K/F)", "Implied volatility (%)")
        add_line(smile, k, chosen.fit.curve.vol(k, chosen.T) * 100, "Fitted smile", lead(), ".2f")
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
            textfont={"color": TEXT},
            marker={"color": partner(), "size": 10},
            hovertemplate="%{y:.2f}%",
        )
        if mine:
            add_position(smile, mine["k"], mine["vol"] * 100)
        show(smile, "desk_smile")

    left, right = st.columns([3, 2])
    fixed = {n: constant_maturity_vol(n, report["T"], report["atm_vol"]) for n in (30, 60, 90)}
    with left, panel("Vol across time", "At the money"):
        term = new_chart("Days to expiry", "Vol (%)", 260)
        add_line(term, report["days"], report["atm_vol"] * 100, "Vol", lead(), ".1f")
        term.update_traces(mode="lines+markers", marker={"size": 7})
        term.update_layout(margin={"t": 8})
        show(term, "term")
        figures([(f"{days} days", vol_text(vol)) for days, vol in fixed.items()])
    whole = whole_smile_vols(slices, analysis_once().points)
    vix = load_once().snapshot["vix"]
    with right, panel("Against VIX", "30 days"):
        figures([("At the money", vol_text(fixed[30]))])
        figures([("Whole smile", vol_text(constant_maturity_vol(30, report["T"], whole)))])
        figures([("VIX, same day", "Not available" if np.isnan(vix) else f"{vix:.1f}%")])
        st.caption(
            "VIX adds up every out-of-the-money option, and gives low strikes the most weight. "
            "Those are the expensive crash puts, so it is usually above at-the-money vol."
        )

    with st.expander("Every expiry"):
        table(
            pd.DataFrame(
                {
                    "Expiry": report["label"],
                    "Days": report["days"].round().astype(int),
                    "At-the-money vol": report["atm_vol"].map("{:.1%}".format),
                    "Risk reversal": report["rr25"].map(points_text),
                    "Butterfly": report["bf25"].map(points_text),
                    "Skew": report["skew_slope"].map("{:+.2f}".format),
                }
            )
        )
        st.caption("Where SPX and SPXW share a date, the one with more quotes is shown.")

with side:
    upward = report["atm_vol"].iloc[-1] > report["atm_vol"].iloc[0]
    explain(
        "DESK",
        (
            "How to read it",
            "A desk does not discuss hundreds of prices. It describes each smile with its "
            "**level**, its **tilt** and its **curvature**.\n\n"
            "- **At-the-money vol** is the vol where the strike equals the forward.\n"
            "- **Risk reversal** is negative when protection against a fall costs more than the "
            "chance of a rise.\n"
            "- **Butterfly** is higher when big moves in either direction are expensive.\n\n"
            + (
                "The term structure slopes **up** here: longer options carry higher vol. That is "
                "the usual shape in calm markets."
                if upward
                else "The term structure slopes **down** here: the market is more worried about "
                "the near future than later. That is typical of stressed markets."
            ),
        ),
        (
            "Formula",
            "$$RR = \\sigma_{25\\Delta C} - \\sigma_{25\\Delta P}$$\n\n"
            "$$BF = \\tfrac{1}{2}(\\sigma_{25\\Delta C} + \\sigma_{25\\Delta P}) - \\sigma_{ATM}$$"
            "\n\nUsing delta instead of a fixed strike makes a one-month smile comparable with a "
            "one-year smile.\n\nBetween expiries we interpolate total variance, because variance "
            "adds up over time and vol does not.",
        ),
    )

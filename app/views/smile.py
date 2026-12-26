"""SMILE: from raw quotes to a volatility smile. Click a dot to make it your position."""

import numpy as np
import pandas as pd
import streamlit as st
from common import (
    analysis_once,
    expiry_labels,
    expiry_picker,
    explain,
    load_once,
    position_on,
    set_position,
    stop_without_curves,
)
from theme import (
    MUTED,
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
    show,
    table,
)

from vollab.config import load_config
from vollab.position import Position

stop_without_curves()
result = analysis_once()
forwards = result.forwards.assign(label=expiry_labels(result.forwards))
points_per_smile = expiry_labels(result.points).value_counts()
best_covered = forwards["label"].map(points_per_smile).fillna(0).argmax()

main, side = st.columns([7, 3])
with main:
    label = expiry_picker(list(forwards["label"]), forwards["label"].iloc[int(best_covered)])
    fit = forwards[forwards["label"] == label].iloc[0]
    points = result.points[expiry_labels(result.points) == label]
    quotes = result.quotes[expiry_labels(result.quotes) == label]
    if fit["note"]:
        notice(f"Check for this expiry: {fit['note']}")
    if points.empty:
        notice("No smile could be built for this expiry", "bad")
        st.stop()

    nearest = points.loc[points["k"].abs().idxmin()]
    with panel("The smile", "Click a dot to choose that option"):
        figures(
            [
                ("Forward price", f"{fit['F']:,.1f}"),
                ("Vol nearest the forward", f"{nearest['iv_mid']:.1%}", "", "key"),
                ("Options in this smile", f"{len(points):,}"),
            ]
        )
        smile = new_chart("Strike", "Implied volatility (%)", 380)
        smile.update_layout(hovermode="closest")
        for option_type, name, colour in [("P", "Puts", partner()), ("C", "Calls", lead())]:
            one = points[points["opt_type"] == option_type]
            add_dots(
                smile,
                one["strike"],
                one["iv_mid"] * 100,
                name,
                colour,
                ".1f",
                error_y={
                    "type": "data",
                    "symmetric": False,
                    "array": (one["iv_ask"] - one["iv_mid"]) * 100,
                    "arrayminus": (one["iv_mid"] - one["iv_bid"]) * 100,
                    "color": colour,
                    "thickness": 1,
                    "width": 0,
                },
                customdata=np.column_stack([one["opt_type"], one["strike"], one["mid"]]),
            )
        smile.update_traces(
            hovertemplate="Strike %{x:,.0f}<br>Vol %{y:.1f}%<br>"
            "Mid %{customdata[2]:,.1f}<extra></extra>"
        )
        mine = position_on(label)
        if mine:
            add_position(smile, st.session_state.profile.position.strike, mine["vol"] * 100)
        mark(smile, fit["F"], f"Forward {fit['F']:,.0f}")
        smile.update_xaxes(tickformat=",.0f")
        event = show(smile, f"smile_{label}", on_select="rerun", selection_mode="points")
        chosen = [p for p in event.selection.points if "customdata" in p]
        if chosen:
            option_type, strike = chosen[0]["customdata"][0], float(chosen[0]["customdata"][1])
            with st.container(horizontal=True, vertical_alignment="bottom"):
                quantity = st.number_input(
                    "Contracts, negative if sold", -1000, 1000, -1, key="smile_quantity"
                )
                word = "call" if option_type == "C" else "put"
                st.button(
                    f"Make the {strike:,.0f} {word} my position",
                    disabled=quantity == 0,
                    on_click=lambda: set_position(
                        Position(option_type, strike, label, int(quantity))
                    ),
                )

    with panel("Where the forward price comes from", f"{fit['pairs']} call-put pairs"):
        window = load_config()["forward"]["window"]
        pairs = quotes.pivot(index="strike", columns="opt_type", values="mid").dropna()
        pairs = pairs[np.abs(pairs.index / fit["F"] - 1) <= window]
        parity = new_chart("Strike", "Call price minus put price", 280)
        add_dots(parity, pairs.index, pairs["C"] - pairs["P"], "Market", partner(), ",.1f")
        fitted = fit["DF"] * (fit["F"] - pairs.index)
        add_line(parity, pairs.index, fitted, "Fitted line", lead(), ",.1f")
        parity.add_hline(y=0, line={"color": MUTED, "width": 1})
        mark(parity, fit["F"], f"Forward {fit['F']:,.0f}")
        parity.update_xaxes(tickformat=",.0f")
        show(parity, "parity")
        figures(
            [
                (
                    "Interest rate implied by options",
                    f"{fit['rate']:.2%}",
                    f"± {2 * fit['rate_error']:.2%}, two standard errors",
                ),
                ("Treasury rate", f"{fit['treasury']:.2%}"),
                ("Largest miss", f"{fit['worst_residual']:.2f}", "index points"),
            ]
        )

    with st.expander("All expiries"):
        table(
            pd.DataFrame(
                {
                    "Expiry": forwards["label"],
                    "Forward": forwards["F"].map("{:,.1f}".format),
                    "Implied rate": forwards["rate"].map("{:.2%}".format),
                    "Treasury": forwards["treasury"].map("{:.2%}".format),
                    "Pairs": forwards["pairs"],
                    "Check": forwards["note"].replace("", "OK"),
                }
            )
        )

with side:
    explain(
        "SMILE",
        (
            "How to read it",
            "Each option price is run backwards through the Black-76 model to find its "
            "volatility. If the model were exactly right, every strike would give the same "
            "number. The pattern they make instead is the **volatility smile**.\n\n"
            "Each dot is one option, and its bar runs from the bid to the ask. Low strikes have "
            "higher volatility because investors pay extra for puts that protect against a "
            "crash.\n\n"
            "We use puts below the forward and calls above it, because out-of-the-money prices "
            "are all time value.",
        ),
        (
            "Formula",
            "$$C - P = DF\\,(F - K)$$\n\nCall minus put is a straight line in the strike. It "
            "crosses zero at the forward price $F$, and its slope is $-DF$.\n\n"
            "The implied interest rate is uncertain for short expiries, because a few days of "
            "interest is tiny compared with the bid-ask spread. The forward is much less "
            "affected, because it is simply where the line crosses zero.",
        ),
    )
    with panel("Quotes removed", f"{len(result.points):,} of {len(load_once().options):,} used"):
        table(pd.DataFrame(result.removed.items(), columns=["Reason", "Quotes"]))
    with panel("Compared with Yahoo", "Yahoo minus ours, median"):
        gap = ((points["yahoo_iv"] - points["iv_mid"]) * 100).groupby(points["opt_type"]).median()
        figures(
            [
                ("Puts", f"{gap.get('P', np.nan):+.1f}", "vol points"),
                ("Calls", f"{gap.get('C', np.nan):+.1f}", "vol points"),
            ]
        )
        st.caption(
            "We never use Yahoo's number as an input. When puts and calls are off in opposite "
            "directions, a different forward price is a likely cause."
        )

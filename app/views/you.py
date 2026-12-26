"""YOU: name, display, position and notes, all saved on this computer."""

import html

import pandas as pd
import streamlit as st
from common import (
    downloaded_expiries,
    load_once,
    position_figures,
    position_value,
    set_position,
    store_profile,
)
from theme import notice, panel, table

from vollab.commands import PAGES
from vollab.data.profile import ACCENTS, DENSITIES
from vollab.position import Position

profile = st.session_state.profile


def save_display() -> None:
    """Save the name and display choices as soon as one changes."""
    profile.name = st.session_state.you_name.strip()
    profile.accent = st.session_state.you_accent
    profile.density = st.session_state.you_density
    store_profile()


main, side = st.columns([7, 3])
with main:
    with panel("My position", "Followed on every page"):
        expiries = downloaded_expiries()
        if not expiries:
            notice("Expiries appear here once option data has been downloaded")
        else:
            saved = profile.position
            spot = load_once().snapshot["spot"]
            with st.form("position", border=False):
                a, b, c = st.columns(3)
                side_word = a.segmented_control(
                    "I have",
                    ["Sold", "Bought"],
                    default="Bought" if saved and saved.quantity > 0 else "Sold",
                    required=True,
                )
                kind = a.segmented_control(
                    "Option",
                    ["Call", "Put"],
                    default="Put" if saved and not saved.is_call else "Call",
                    required=True,
                )
                contracts = b.number_input(
                    "Contracts", 1, 1000, abs(saved.quantity) if saved else 1
                )
                strike = b.number_input(
                    "Strike",
                    1.0,
                    20_000.0,
                    saved.strike if saved else float(round(spot / 25) * 25),
                    step=25.0,
                )
                known = saved.expiry in expiries if saved else False
                expiry = c.selectbox(
                    "Expiry", expiries, index=expiries.index(saved.expiry) if known else 0
                )
                if st.form_submit_button("Save position", type="primary"):
                    quantity = int(contracts) if side_word == "Bought" else -int(contracts)
                    set_position(Position(kind[0], float(strike), expiry, quantity))
                    st.rerun()
        if profile.position:
            value = position_value()
            if value:
                position_figures(value)
            st.button("Remove position", on_click=set_position, args=(None,))

    with panel("Name and display"):
        a, b, c = st.columns(3)
        a.text_input("Name in the header", profile.name, key="you_name", on_change=save_display)
        b.segmented_control(
            "Accent",
            ACCENTS,
            default=profile.accent,
            key="you_accent",
            on_change=save_display,
            required=True,
        )
        c.segmented_control(
            "Density",
            DENSITIES,
            default=profile.density,
            key="you_density",
            on_change=save_display,
            required=True,
        )

    with panel("All my notes", "Write them on each page"):
        written = [(code, profile.notes[code]) for code in PAGES if profile.notes.get(code)]
        if written:
            table(pd.DataFrame(written, columns=["Page", "Note"]), words=True)
        else:
            notice("Nothing yet. Every page has a notes box in its right column")

with side:
    with panel("Command line", "Press / to start"):
        table(
            pd.DataFrame(
                [
                    ("SURF", "Open a page"),
                    ("SMILE MAR27", "Open a page at an expiry"),
                    ("POS -1 7400 C MAR27", "Sell one 7,400 call"),
                    ("POS CLEAR", "Remove the position"),
                ],
                columns=["Type", "What it does"],
            ),
            words=True,
        )
    with panel("Privacy"):
        st.caption(
            "Your name, position and notes are saved in "
            f"{html.escape('data/profile.json')} on this computer. Git ignores that folder, and "
            "nothing is sent anywhere."
        )

"""Data, settings and page pieces shared by every page of the website."""

import numpy as np
import pandas as pd
import streamlit as st
from theme import figures, money, notice, panel, tone

from vollab.config import load_config
from vollab.data import launch
from vollab.data.profile import load_profile, save_profile
from vollab.position import Position, value_position
from vollab.smile import Analysis, analyse
from vollab.surface import Slice, fit_surface, smile_label

PROFILE_FILE = "profile.json"  # beside the database, in the folder that git ignores


# ---- Data, computed once per launch --------------------------------------------------------------


@st.cache_resource(show_spinner="Downloading the option chain and index history")
def load_once() -> launch.LaunchData:
    """Fetch data once per launch. Clicking around the site reuses this copy."""
    return launch.refresh(load_config())


@st.cache_resource(show_spinner="Computing implied volatilities")
def analysis_once() -> Analysis:
    """Turn the launch data into forwards and implied vols, once per launch."""
    data = load_once()
    return analyse(data.options, data.snapshot["quote_ts"], data.yields, load_config())


@st.cache_resource(show_spinner="Fitting the curves")
def surface_once(repair: bool) -> tuple[list[Slice], list[str]]:
    """Fit every smile, once per launch for each setting of the repair switch."""
    points = analysis_once().points
    return ([], []) if points.empty else fit_surface(points, load_config()["svi"], repair)


def stop_without_data() -> None:
    """Show a message instead of the page when there is no option data at all."""
    if load_once().snapshot is None:
        notice("No option data could be downloaded and none is saved yet. Restart the site", "bad")
        st.stop()


def stop_without_curves() -> None:
    """Show a message instead of the page when no smile could be fitted."""
    stop_without_data()
    if not surface_once(False)[0]:
        notice("The saved quotes are too thin to build a smile. Restart after 16:00 Paris", "bad")
        st.stop()


def expiry_labels(rows: pd.DataFrame) -> pd.Series:
    """Name the smile of each row, for example "19 Mar 2027 (SPX)"."""
    return rows["expiry"].dt.strftime("%d %b %Y") + " (" + rows["root"] + ")"


def downloaded_expiries() -> list[str]:
    """Return the names of all smiles in the current data, soonest first."""
    data = load_once()
    if data.snapshot is None:
        return []
    pairs = data.options[["expiry", "root"]].drop_duplicates().sort_values(["expiry", "root"])
    return [smile_label(expiry, root) for expiry, root in pairs.itertuples(index=False)]


# ---- Your settings -------------------------------------------------------------------------------


def profile_path():
    return load_config()["database"].parent / PROFILE_FILE


def start_profile() -> None:
    """Load the saved settings at the start of a visit."""
    if "profile" not in st.session_state:
        st.session_state.profile = load_profile(profile_path())
        if st.session_state.profile.position:
            st.session_state.expiry = st.session_state.profile.position.expiry


def store_profile() -> None:
    save_profile(profile_path(), st.session_state.profile)


def set_position(position: Position | None) -> None:
    """Save a new position, or remove it, and move every page to its expiry."""
    st.session_state.profile.position = position
    if position:
        st.session_state.expiry = position.expiry
    store_profile()


def position_market() -> dict | None:
    """Return the market inputs for the position, or None if its expiry was not downloaded."""
    position = st.session_state.profile.position
    if position is None or load_once().snapshot is None:
        return None
    match = [s for s in surface_once(False)[0] if s.label == position.expiry]
    if not match:
        return None
    rows = analysis_once().forwards
    row = rows[(rows["expiry"] == match[0].expiry) & (rows["root"] == match[0].root)].iloc[0]
    return {
        "curve": match[0].fit.curve,
        "T": match[0].T,
        "F": row["F"],
        "DF": row["DF"],
        "spot": load_once().snapshot["spot"],
    }


def position_value() -> dict | None:
    """Return the value and Greeks of the position, or None if it cannot be valued."""
    market = position_market()
    return value_position(st.session_state.profile.position, **market) if market else None


def position_on(label: str) -> dict | None:
    """Return the position's value only if it belongs to this smile, for marking charts."""
    position = st.session_state.profile.position
    return position_value() if position and position.expiry == label else None


# ---- Pieces of a page ----------------------------------------------------------------------------


def expiry_picker(labels: list[str], default: str) -> str:
    """Let the user pick an expiry, and remember it on every page."""
    key = "expiry_choice"
    remembered = st.session_state.get("expiry")
    st.session_state[key] = remembered if remembered in labels else default

    def remember() -> None:
        st.session_state.expiry = st.session_state[key]

    return st.selectbox("Expiry", labels, key=key, on_change=remember)


def explain(code: str, *sections: tuple[str, str]) -> None:
    """Fill the explanation column: what to look at, the formula, and the user's notes."""
    for title, text in sections:
        with panel(title), st.container(key=f"explain-{code}-{title}".replace(" ", "-")):
            st.markdown(text)
    notes = st.session_state.profile.notes
    key = f"note_{code}"

    def keep() -> None:
        notes[code] = st.session_state[key]
        store_profile()

    with panel("My notes", "saved on this computer"):
        st.text_area(
            "My notes",
            value=notes.get(code, ""),
            key=key,
            on_change=keep,
            height=120,
            placeholder="Your own words for this page",
            label_visibility="collapsed",
        )


def position_figures(value: dict) -> None:
    """Show the value and Greeks of the position in dollars."""
    figures(
        [
            ("Value", money(value["value"])),
            ("Delta", money(value["delta"]), "index up 1 point"),
            ("Gamma", f"{value['gamma']:+,.2f}", "delta change per point"),
            ("Vega", money(value["vega"]), "vol up 1 point"),
            ("Theta", money(value["theta"]), "one day passes", tone(value["theta"])),
        ]
    )


def vol_text(value: float) -> str:
    """Show a vol as a percentage, or say that it is not quoted."""
    return "Not quoted" if np.isnan(value) else f"{value:.1%}"

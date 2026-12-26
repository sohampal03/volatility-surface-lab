"""The look of the terminal: colours, styles, panels, tables and charts."""

import html
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.colors import sample_colorscale
from streamlit import config

STYLESHEET = Path(__file__).with_name("terminal.css")

PAGE, PANEL, RAISED = "#0f0f10", "#161617", "#232325"
TEXT, SECOND, MUTED = "#ededed", "#a1a1a6", "#85858b"
HAIRLINE, GRID = "rgba(237,237,237,0.10)", "rgba(237,237,237,0.07)"
GAIN, LOSS = "#4cc38a", "#e5484d"
AMBER, BLUE, CYAN = "#f0a020", "#5a9fe0", "#3cc3d6"
MONO = "'IBM Plex Mono', Menlo, monospace"

# Each accent has a partner for charts that must tell two series apart.
ACCENTS = {"Amber": (AMBER, BLUE), "Cyan": (CYAN, AMBER), "White": (TEXT, BLUE)}
SPACING = {"Compact": ("12px", "8px"), "Comfortable": ("20px", "16px")}


def lead() -> str:
    """Return the accent: the one colour for the thing that matters most in a chart."""
    return ACCENTS[st.session_state.profile.accent][0]


def partner() -> str:
    """Return the second chart colour, clearly different from the accent."""
    return ACCENTS[st.session_state.profile.accent][1]


def share_accent() -> None:
    """Give Streamlit the accent, because it draws its own sliders and buttons.

    Call this after ``st.navigation``. An earlier restart would forget which page was asked for.
    """
    if config.get_option("theme.primaryColor") != lead():
        config.set_option("theme.primaryColor", lead())
        st.rerun()


def apply_style() -> None:
    """Load the terminal stylesheet for the chosen accent and density."""
    padding, gap = SPACING[st.session_state.profile.density]
    variables = {
        "accent": lead(),
        "pad": padding,
        "gap": gap,
        "text": TEXT,
        "second": SECOND,
        "muted": MUTED,
        "page": PAGE,
        "panel": PANEL,
        "raised": RAISED,
        "hairline": HAIRLINE,
        "grid": GRID,
        "gain": GAIN,
        "loss": LOSS,
        "mono": MONO,
    }
    root = " ".join(f"--{name}: {value};" for name, value in variables.items())
    st.html(f"<style>:root {{ {root} }}\n{STYLESHEET.read_text()}</style>")


# ---- Words and numbers -------------------------------------------------------------------------


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def money(value: float, sign: bool = True) -> str:
    """Show whole dollars, such as "-$1,240"."""
    prefix = "-" if value < 0 else "+" if sign else ""
    return f"{prefix}${abs(value):,.0f}"


def tone(value: float) -> str:
    return "gain" if value > 0 else "loss" if value < 0 else ""


@contextmanager
def panel(title: str, meta: str = "") -> Iterator[None]:
    """Draw one terminal panel with a title and a quiet note on the right."""
    with st.container(key=f"panel-{slug(title)}"):
        st.html(
            f'<div class="head"><span>{html.escape(title)}</span>'
            f"<span>{html.escape(meta)}</span></div>"
        )
        yield


def figures(items: list[tuple]) -> None:
    """Show a row of numbers. Each item is (label, value, note, style), the last two optional."""
    cells = []
    for item in items:
        label, value, note, style = (*item, "", "")[:4]
        extra = f"<em>{html.escape(note)}</em>" if note else ""
        cells.append(
            f"<div><small>{html.escape(label)}</small>"
            f'<b class="{style}">{html.escape(value)}</b>{extra}</div>'
        )
    st.html(f'<div class="figures">{"".join(cells)}</div>')


def table(rows: pd.DataFrame, words: bool = False) -> None:
    """Show a small table. ``words`` is for tables of text instead of numbers."""
    body = rows.to_html(index=False, border=0, classes="t words" if words else "t", na_rep="")
    st.html(f'<div class="wrap">{body}</div>')


def notice(text: str, kind: str = "") -> None:
    """Show one message. ``kind`` is "good", "bad" or nothing."""
    st.html(f'<div class="notice {kind}">{html.escape(text)}</div>')


# ---- Charts ------------------------------------------------------------------------------------


def shades(count: int) -> list[str]:
    """Return steps of one colour, dim to bright, for things with an order such as maturity."""
    positions = [0.15 + 0.85 * i / max(count - 1, 1) for i in range(count)]
    return sample_colorscale([PAGE, lead()], positions)


def new_chart(x_title: str, y_title: str, height: int = 320) -> go.Figure:
    """Return an empty chart in the terminal's style."""
    axis = {
        "automargin": True,
        "zeroline": False,
        "linecolor": HAIRLINE,
        "tickfont": {"color": MUTED},
    }
    figure = go.Figure()
    figure.update_layout(
        height=height,
        hovermode="x unified",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"color": SECOND, "family": MONO, "size": 12},
        hoverlabel={"bgcolor": RAISED, "bordercolor": RAISED, "font": {"color": TEXT}},
        margin={"l": 8, "r": 8, "t": 32, "b": 8},
        legend={"orientation": "h", "y": 1.14, "x": 0},
        xaxis={"title": x_title, "showgrid": False} | axis,
        yaxis={"title": y_title, "gridcolor": GRID} | axis,
    )
    return figure


def add_line(figure: go.Figure, x, y, name: str, colour: str, number_format: str, **line) -> None:
    """Add one line with a hover value."""
    figure.add_scatter(
        x=x,
        y=y,
        name=name,
        mode="lines",
        line={"color": colour, "width": 2} | line,
        hovertemplate=f"%{{y:{number_format}}}",
    )


def add_dots(figure: go.Figure, x, y, name: str, colour: str, number_format: str, **extra) -> None:
    """Add one set of dots with a hover value."""
    figure.add_scatter(
        x=x,
        y=y,
        name=name,
        mode="markers",
        marker={"color": colour, "size": 6},
        hovertemplate=f"%{{y:{number_format}}}",
        **extra,
    )


def mark(figure: go.Figure, x: float, text: str, colour: str = MUTED) -> None:
    """Add a labelled vertical dotted line."""
    figure.add_vline(
        x=x,
        line={"color": colour, "width": 1, "dash": "dot"},
        annotation={"text": text, "font": {"color": TEXT, "size": 12}},
    )


def add_position(figure: go.Figure, x: float, y: float) -> None:
    """Mark the user's own option on a chart."""
    if np.isfinite(x) and np.isfinite(y):
        figure.add_scatter(
            x=[x],
            y=[y],
            name="Mine",
            mode="markers",
            marker={
                "color": PANEL,
                "size": 13,
                "symbol": "diamond",
                "line": {"color": TEXT, "width": 2},
            },
            hovertemplate="%{y:.2f}",
        )


def show(figure: go.Figure, key: str, **options):
    """Draw a chart without Plotly's toolbar."""
    return st.plotly_chart(
        figure,
        key=key,
        theme=None,
        width="stretch",
        config={"displayModeBar": False, "scrollZoom": False},
        **options,
    )

"""Pieces shared by every page of the website."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from vollab.config import load_config
from vollab.data import launch
from vollab.smile import Analysis, analyse

BLUE, ORANGE = "#257de0", "#f47230"
INK, MUTED, GRID = "#191919", "#666666", "#e7e7e7"


@st.cache_resource(show_spinner="Downloading today's option chain and index history...")
def load_once() -> launch.LaunchData:
    """Fetch data once per launch. Clicking around the site reuses this copy."""
    return launch.refresh(load_config())


@st.cache_resource(show_spinner="Computing implied volatilities...")
def analysis_once() -> Analysis:
    """Turn the launch data into forwards and implied vols, once per launch."""
    data = load_once()
    return analyse(data.options, data.snapshot["quote_ts"], data.yields, load_config())


def stop_without_data() -> None:
    """Show a message instead of the page when there is no option data at all."""
    if load_once().snapshot is None:
        st.error("No option data could be downloaded and none is saved yet. Restart to try again.")
        st.stop()


def expiry_labels(table: pd.DataFrame) -> pd.Series:
    """Name each smile, for example "19 Mar 2027 (SPX)"."""
    return table["expiry"].dt.strftime("%d %b %Y") + " (" + table["root"] + ")"


def new_chart(x_title: str, y_title: str, height: int = 420) -> go.Figure:
    """Return an empty chart in the site's style."""
    figure = go.Figure()
    figure.update_layout(
        height=height,
        hovermode="x unified",
        plot_bgcolor="white",
        font={"color": MUTED},
        margin={"l": 10, "r": 10, "t": 40, "b": 10},
        legend={"orientation": "h", "y": 1.12, "x": 0},
        xaxis={"title": x_title, "showgrid": False},
        yaxis={"title": y_title, "gridcolor": GRID},
    )
    return figure


def add_line(figure: go.Figure, x, y, name: str, colour: str, number_format: str) -> None:
    """Add one line with a hover value."""
    figure.add_scatter(
        x=x,
        y=y,
        name=name,
        mode="lines",
        line={"color": colour, "width": 2},
        hovertemplate=f"%{{y:{number_format}}}",
    )


def mark(figure: go.Figure, x: float, text: str) -> None:
    """Add a labelled vertical dotted line."""
    figure.add_vline(
        x=x,
        line={"color": MUTED, "width": 1, "dash": "dot"},
        annotation={"text": text, "font": {"color": INK}},
    )

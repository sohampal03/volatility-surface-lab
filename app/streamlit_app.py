"""The vollab website. Run with: streamlit run app/streamlit_app.py"""

import logging

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from vollab.config import load_config
from vollab.data import launch

logging.basicConfig(level=logging.INFO)

CALL, PUT = "#257de0", "#f47230"
INK, MUTED, GRID = "#191919", "#666666", "#e7e7e7"
STRIKE_WINDOW = 0.10  # show strikes within 10% of the index level

st.set_page_config(page_title="vollab", layout="wide")


@st.cache_resource(show_spinner="Downloading today's option chain and index history...")
def load_once() -> launch.LaunchData:
    """Fetch data once per launch. Clicking around the site reuses this copy."""
    return launch.refresh(load_config())


def price_chart(chain: pd.DataFrame, spot: float) -> go.Figure:
    """Plot call and put mid prices against strike."""
    figure = go.Figure()
    for option_type, name, colour in [("C", "Calls", CALL), ("P", "Puts", PUT)]:
        side = chain[chain["opt_type"] == option_type]
        figure.add_scatter(
            x=side["strike"],
            y=side["mid"],
            name=name,
            mode="lines",
            line={"color": colour, "width": 2},
            hovertemplate="%{y:,.1f}",
        )
    figure.add_vline(
        x=spot,
        line={"color": MUTED, "width": 1, "dash": "dot"},
        annotation={"text": f"Index {spot:,.0f}", "font": {"color": INK}},
    )
    figure.update_layout(
        height=420,
        hovermode="x unified",
        plot_bgcolor="white",
        font={"color": MUTED},
        margin={"l": 10, "r": 10, "t": 40, "b": 10},
        legend={"orientation": "h", "y": 1.12, "x": 0},
        xaxis={"title": "Strike", "showgrid": False, "tickformat": ",.0f"},
        yaxis={"title": "Mid price (index points)", "gridcolor": GRID, "rangemode": "tozero"},
    )
    return figure


st.title("Implied volatility and delta hedging lab")
st.write(
    "Option prices contain a forecast: how much the market expects the S&P 500 to move. "
    "This project extracts that forecast, checks it for errors, and tests what happens "
    "when you sell it and hedge."
)

data = load_once()
for problem in data.problems:
    st.warning(problem)
if data.snapshot is None:
    st.error("No option data could be downloaded and none is saved yet. Restart to try again.")
    st.stop()

snapshot, options = data.snapshot, data.options
quote_time = snapshot["quote_ts"].tz_convert("Europe/Paris")
market_open = snapshot["market_state"] == "REGULAR"

st.header("Step 1: the raw option prices")
index_col, time_col, count_col, status_col = st.columns(4)
index_col.metric("S&P 500", f"{snapshot['spot']:,.2f}")
time_col.metric("Index price time (Paris)", quote_time.strftime("%d %b, %H:%M"))
count_col.metric("Option quotes", f"{len(options):,}")
status_col.metric("Download", snapshot["status"].capitalize())

if not market_open:
    st.info(
        "US markets were closed at this download, so bid-ask spreads can be wide. "
        "For cleaner prices, launch the site between about 15:45 and 22:00 Paris time on a "
        "US trading day."
    )

options["label"] = options["expiry"].dt.strftime("%d %b %Y") + " (" + options["root"] + ")"
label = st.selectbox("Expiry", options["label"].unique())
expiry_chain = options[options["label"] == label]
usable = expiry_chain[(expiry_chain["bid"] > 0) & (expiry_chain["ask"] > expiry_chain["bid"])]
usable = usable.assign(mid=(usable["bid"] + usable["ask"]) / 2)
near = usable[(usable["strike"] / snapshot["spot"] - 1).abs() <= STRIKE_WINDOW]

st.plotly_chart(price_chart(near, snapshot["spot"]), width="stretch")
st.caption(
    f"{len(usable):,} of {len(expiry_chain):,} quotes for this expiry have a usable bid and ask. "
    f"The chart shows strikes within {STRIKE_WINDOW:.0%} of the index."
)
st.markdown(
    "**How to read it.** A call gains value as its strike falls and a put as its strike rises. "
    "The two lines cross where the strike equals the **forward price**, because there "
    "C - P = DF x (F - K) = 0. Step 3 uses this to find the forward from option prices alone."
)
with st.expander("See the raw quotes"):
    st.dataframe(
        usable[["contract_symbol", "strike", "opt_type", "bid", "ask", "mid", "volume"]],
        hide_index=True,
    )

st.header("How the project works")
st.markdown(
    """
| Step | Question it answers | Status |
|---|---|---|
| 1. Data | What are options trading at? | Built |
| 2. Pricing | What is an option worth for a given volatility? | Next |
| 3. Implied volatility | What volatility does each price imply? | Planned |
| 4. Smile and arbitrage | Is there one consistent curve through the points? | Planned |
| 5. Desk measures | How would a trader summarise the surface? | Planned |
| 6. Risk premium | Is implied volatility usually higher than what happens? | Planned |
| 7. Hedging lab | What do you earn by selling options and hedging? | Planned |
"""
)
st.caption(
    "Data: Yahoo Finance and FRED, for personal and educational use. Downloaded only when the "
    "site launches."
)

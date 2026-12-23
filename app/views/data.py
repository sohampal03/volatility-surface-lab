"""Page 1: the raw option prices."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from common import (
    BLUE,
    ORANGE,
    add_line,
    expiry_labels,
    load_once,
    mark,
    new_chart,
    stop_without_data,
)

from vollab.config import load_config
from vollab.data.yahoo import is_stale

STRIKE_WINDOW = 0.10  # show strikes within 10% of the index level


def price_chart(chain: pd.DataFrame, spot: float) -> go.Figure:
    """Plot call and put mid prices against strike."""
    figure = new_chart("Strike", "Mid price (index points)")
    for option_type, name, colour in [("C", "Calls", BLUE), ("P", "Puts", ORANGE)]:
        side = chain[chain["opt_type"] == option_type]
        add_line(figure, side["strike"], side["mid"], name, colour, ",.1f")
    mark(figure, spot, f"Index {spot:,.0f}")
    figure.update_xaxes(tickformat=",.0f")
    figure.update_yaxes(rangemode="tozero")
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
stop_without_data()

snapshot, options = data.snapshot, data.options
quote_time = snapshot["quote_ts"].tz_convert("Europe/Paris")
market_open = snapshot["market_state"] == "REGULAR"
max_age = load_config()["download"]["max_quote_age_minutes"]
stale = is_stale(snapshot["ts_utc"], snapshot["quote_ts"], snapshot["market_state"], max_age)

st.header("Step 1: the raw option prices")
index_col, time_col = st.columns(2)
count_col, status_col = st.columns(2)
index_col.metric("S&P 500", f"{snapshot['spot']:,.2f}")
time_col.metric("Index price time (Paris)", quote_time.strftime("%d %b, %H:%M"))
count_col.metric("Option quotes", f"{len(options):,}")
status_col.metric("Download", snapshot["status"].capitalize())

if stale:
    st.warning(
        "The market is open, but Yahoo still shows old prices. This happens in the first half "
        "hour of trading. Restart the site after 16:00 Paris time for reliable results."
    )
elif not market_open:
    st.info(
        "US markets were closed at this download, so bid-ask spreads can be wide. "
        "For cleaner prices, launch the site between about 16:00 and 22:00 Paris time on a "
        "US trading day."
    )

labels = expiry_labels(options)
label = st.selectbox("Expiry", labels.unique())
expiry_chain = options[labels == label]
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
| 2. Pricing | What is an option worth for a given volatility? | Built |
| 3. Implied volatility | What volatility does each price imply? | Built |
| 4. Smile and arbitrage | Is there one consistent curve through the points? | Built |
| 5. Desk measures | How would a trader summarise the surface? | Built |
| 6. Risk premium | Is implied volatility usually higher than what happens? | Built |
| 7. Hedging lab | What do you earn by selling options and hedging? | Built |
"""
)
st.caption(
    "Data: Yahoo Finance and FRED, for personal and educational use. Downloaded only when the "
    "site launches."
)

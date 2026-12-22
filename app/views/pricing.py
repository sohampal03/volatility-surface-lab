"""Page 2: option prices, Greeks and implied volatility, with inputs to play with."""

import numpy as np
import pandas as pd
import streamlit as st
from common import BLUE, ORANGE, add_line, mark, new_chart

from vollab.implied_vol import implied_vol
from vollab.pricing import bsm_greeks, bsm_price

REASONS = {
    "below_intrinsic": "This price is at or below the option's minimum value, so no volatility "
    "can produce it. In real data this usually means a stale or bad quote.",
    "above_maximum": "This price is above the most the option could ever be worth.",
    "vol_out_of_range": "The volatility needed is outside 0.01% to 500%.",
}

st.title("Step 2: what is an option worth?")
st.write(
    "The Black-Scholes-Merton model turns five known inputs and one unknown, **volatility**, "
    "into a price. Change the inputs and watch what happens. The starting values are the "
    "textbook example in Hull, chapter 15."
)

left, middle, right = st.columns(3)
spot = left.number_input("Index level S", 1.0, 10_000.0, 42.0)
strike = left.number_input("Strike K", 1.0, 10_000.0, 40.0)
months = middle.number_input("Months to expiry", 0.1, 36.0, 6.0, step=0.5)
vol = middle.number_input("Volatility (%)", 1.0, 200.0, 20.0) / 100
rate = right.number_input("Interest rate (%)", -5.0, 20.0, 10.0) / 100
dividend = right.number_input("Dividend yield (%)", 0.0, 20.0, 0.0) / 100
is_call = st.radio("Option type", ["Call", "Put"], horizontal=True) == "Call"
years = months / 12

price = float(bsm_price(spot, strike, years, vol, rate, dividend, is_call))
price_col, intrinsic_col, time_col = st.columns(3)
intrinsic = max(spot - strike if is_call else strike - spot, 0)
price_col.metric("Model price", f"{price:,.2f}")
intrinsic_col.metric("Intrinsic value", f"{intrinsic:,.2f}")
time_col.metric("Time value", f"{price - intrinsic:,.2f}")

spots = np.linspace(0.6 * strike, 1.4 * strike, 201)
chart = new_chart("Index level", "Option value")
today = bsm_price(spots, strike, years, vol, rate, dividend, is_call)
at_expiry = np.maximum(spots - strike if is_call else strike - spots, 0)
add_line(chart, spots, today, "Today", BLUE, ",.2f")
add_line(chart, spots, at_expiry, "At expiry", ORANGE, ",.2f")
mark(chart, strike, f"Strike {strike:,.0f}")
st.plotly_chart(chart, width="stretch")
st.markdown(
    "**How to read it.** The gap between the lines is time value: what you pay for the chance "
    "of a big move. The blue line is **curved**, and that curvature is gamma. An option buyer "
    "gains more from a move in their favour than they lose from the same move against them."
)

st.header("The Greeks: what moves the price")
greeks = bsm_greeks(spot, strike, years, vol, rate, dividend, is_call)
st.dataframe(
    pd.DataFrame(
        [
            ("Delta", greeks["delta"], "Price change if the index rises 1 point"),
            ("Gamma", greeks["gamma"], "Delta change if the index rises 1 point"),
            ("Vega", greeks["vega"] / 100, "Price change if volatility rises 1 vol point"),
            ("Theta", greeks["theta"] / 365, "Price change as one calendar day passes"),
            (
                "Rho",
                greeks["rho"] / 100,
                "Price change if the interest rate rises 1 percentage point",
            ),
        ],
        columns=["Greek", "Value", "What it measures"],
    ).style.format({"Value": "{:,.4f}"}),
    hide_index=True,
)
st.markdown(
    "These are for someone who **owns** the option. Gamma is positive and theta is usually "
    "negative: you pay a little each day to own the curvature. A seller has the opposite signs, "
    "and that trade-off is what the hedging lab in step 7 will test."
)

st.header("Running the model backwards: implied volatility")
st.write(
    "In the market we see the price, not the volatility. So we search for the volatility that "
    "makes the model match the price."
)
market_price = st.number_input("Market price", 0.0, 10_000.0, round(price * 1.1, 2))
forward, discount = spot * np.exp((rate - dividend) * years), np.exp(-rate * years)
implied, reason = implied_vol(market_price, forward, strike, years, discount, is_call)
if reason == "ok":
    st.metric("Implied volatility", f"{float(implied):.2%}")
    st.caption(f"You assumed {vol:.2%}, which gives a price of {price:,.2f}.")
else:
    st.warning(REASONS.get(str(reason), f"No answer found ({reason})."))

"""OPT: option prices, Greeks and implied volatility, with inputs to play with."""

import numpy as np
import pandas as pd
import streamlit as st
from common import explain, position_market
from theme import add_line, figures, lead, mark, new_chart, notice, panel, partner, show, table

from vollab.implied_vol import implied_vol
from vollab.position import value_position
from vollab.pricing import bsm_greeks, bsm_price

REASONS = {
    "below_intrinsic": "This price is at or below the option's minimum value, so no volatility "
    "can produce it. In real data this usually means a stale or bad quote",
    "above_maximum": "This price is above the most the option could ever be worth",
    "vol_out_of_range": "The volatility needed is outside 0.01% to 500%",
}
HULL = {
    "opt_spot": 42.0,
    "opt_strike": 40.0,
    "opt_months": 6.0,
    "opt_vol": 20.0,
    "opt_rate": 10.0,
    "opt_dividend": 0.0,
    "opt_type": "Call",
}
# Name, unit shown to the user, and what to divide the model's number by.
GREEKS = {
    "Delta": ("delta", "Price change if the index rises 1 point", 1),
    "Gamma": ("gamma", "Delta change if the index rises 1 point", 1),
    "Vega": ("vega", "Price change if vol rises 1 point", 100),
    "Theta": ("theta", "Price change as one day passes", 365),
    "Rho": ("rho", "Price change if the interest rate rises 1 point", 100),
}

for name, value in HULL.items():
    # Writing the value back keeps the inputs when the user visits another page.
    st.session_state[name] = st.session_state.get(name, value)


def use_position() -> None:
    """Copy the user's position into the calculator."""
    position, market = st.session_state.profile.position, position_market()
    r = -np.log(market["DF"]) / market["T"]
    q = r - np.log(market["F"] / market["spot"]) / market["T"]
    st.session_state.update(
        opt_spot=float(market["spot"]),
        opt_strike=float(position.strike),
        opt_months=float(np.clip(market["T"] * 12, 0.1, 36)),
        opt_vol=value_position(position, **market)["vol"] * 100,
        opt_rate=float(np.clip(r * 100, -5, 20)),
        opt_dividend=float(np.clip(q * 100, -5, 20)),
        opt_type="Call" if position.is_call else "Put",
    )


main, side = st.columns([7, 3])
with main:
    with panel("Inputs", "Starts on the example in Hull, chapter 15"):
        a, b, c = st.columns(3)
        spot = a.number_input("Index level S", 1.0, 20_000.0, key="opt_spot")
        strike = a.number_input("Strike K", 1.0, 20_000.0, key="opt_strike")
        months = b.number_input("Months to expiry", 0.1, 36.0, step=0.5, key="opt_months")
        vol = b.number_input("Volatility (%)", 1.0, 200.0, key="opt_vol") / 100
        rate = c.number_input("Interest rate (%)", -5.0, 20.0, key="opt_rate") / 100
        dividend = c.number_input("Dividend yield (%)", -5.0, 20.0, key="opt_dividend") / 100
        with st.container(horizontal=True, vertical_alignment="bottom"):
            kind = st.segmented_control("Option", ["Call", "Put"], key="opt_type", required=True)
            st.button(
                "Use my position",
                on_click=use_position,
                disabled=position_market() is None,
                help="Fills in your saved option and today's market",
            )
            st.button("Back to Hull", on_click=lambda: st.session_state.update(HULL))
    is_call, years = kind == "Call", months / 12
    inputs = (spot, strike, years, vol, rate, dividend, is_call)
    price, greeks = float(bsm_price(*inputs)), bsm_greeks(*inputs)
    intrinsic = max(spot - strike if is_call else strike - spot, 0)

    with panel("Price"):
        figures(
            [
                ("Model price", f"{price:,.2f}", "", "key"),
                ("Intrinsic value", f"{intrinsic:,.2f}"),
                ("Time value", f"{price - intrinsic:,.2f}"),
            ]
        )
        view = st.segmented_control(
            "Chart", ["Price", *GREEKS], default="Price", key="opt_view", required=True
        )
        spots = np.linspace(0.6 * strike, 1.4 * strike, 201)
        if view == "Price":
            chart = new_chart("Index level", "Option value")
            at_expiry = np.maximum(spots - strike if is_call else strike - spots, 0)
            today = bsm_price(spots, *inputs[1:])
            add_line(chart, spots, at_expiry, "At expiry", partner(), ",.2f")
            add_line(chart, spots, today, "Today", lead(), ",.2f")
        else:
            key, meaning, scale = GREEKS[view]
            chart = new_chart("Index level", meaning)
            add_line(
                chart, spots, bsm_greeks(spots, *inputs[1:])[key] / scale, view, lead(), ",.4f"
            )
        mark(chart, strike, f"Strike {strike:,.0f}")
        show(chart, "opt_chart")

    left, right = st.columns([3, 2])
    with left, panel("The Greeks", "For someone who owns the option"):
        table(
            pd.DataFrame(
                [
                    (name, f"{float(greeks[key]) / scale:,.4f}", meaning)
                    for name, (key, meaning, scale) in GREEKS.items()
                ],
                columns=["Greek", "Value", "What it measures"],
            )
        )
    with right, panel("Implied volatility", "The model run backwards"):
        market_price = st.number_input("Market price", 0.0, 20_000.0, round(price * 1.1, 2))
        forward, discount = spot * np.exp((rate - dividend) * years), np.exp(-rate * years)
        implied, reason = implied_vol(market_price, forward, strike, years, discount, is_call)
        if reason == "ok":
            figures([("Implied volatility", f"{float(implied):.2%}", f"Your input is {vol:.2%}")])
        else:
            notice(REASONS.get(str(reason), f"No answer found ({reason})"), "bad")

with side:
    explain(
        "OPT",
        (
            "How to read it",
            "The model turns five known inputs and one unknown, **volatility**, into a price.\n\n"
            "The gap between the two lines is time value: what you pay for the chance of a big "
            "move. The line for today is **curved**, and that curvature is gamma. An option buyer "
            "gains more from a move in their favour than they lose from the same move against "
            "them.\n\n"
            "Gamma is positive and theta is usually negative: you pay a little each day to own "
            "the curvature. A seller has the opposite signs, and `HEDGE` tests that trade-off.",
        ),
        (
            "Formula",
            "$$c = DF\\,[F N(d_1) - K N(d_2)]$$\n\n"
            "$$d_1 = \\frac{\\ln(F/K) + \\frac{1}{2}\\sigma^2 T}{\\sigma\\sqrt{T}}$$\n\n"
            "In the market we see the price, not the volatility. So we search for the $\\sigma$ "
            "that makes the model match the price.",
        ),
    )

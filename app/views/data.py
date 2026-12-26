"""DATA: the raw option prices."""

import html

import pandas as pd
import streamlit as st
from common import expiry_labels, expiry_picker, explain, load_once, stop_without_data
from theme import add_line, figures, lead, mark, new_chart, notice, panel, partner, show, table

from vollab.config import load_config
from vollab.data.yahoo import is_stale

STRIKE_WINDOW = 0.10  # the chart shows strikes within 10% of the index level


def option_chain(quotes: pd.DataFrame, spot: float, rows: int) -> str:
    """Return the classic screen: calls on the left, strikes in the middle, puts on the right."""
    wide = quotes.pivot_table(
        index="strike", columns="opt_type", values=["bid", "ask", "volume"], aggfunc="first"
    )
    nearest = int(abs(wide.index - spot).argmin())
    wide = wide.iloc[max(nearest - rows // 2, 0) : nearest + rows // 2 + 1]
    at_the_money = min(wide.index, key=lambda strike: abs(strike - spot))
    position = st.session_state.profile.position
    mine = position.strike if position and position.expiry == label else None

    def cell(strike: float, field: str, option_type: str) -> str:
        if (field, option_type) not in wide.columns:
            return "<td></td>"
        value = wide.loc[strike, (field, option_type)]
        digits = ",.0f" if field == "volume" else ",.1f"
        return f"<td>{'' if pd.isna(value) else format(value, digits)}</td>"

    body = []
    for strike in wide.index:
        marks = [
            name for name, on in (("atm", strike == at_the_money), ("mine", strike == mine)) if on
        ]
        calls = "".join(cell(strike, f, "C") for f in ("volume", "bid", "ask"))
        puts = "".join(cell(strike, f, "P") for f in ("bid", "ask", "volume"))
        body.append(
            f'<tr class="{" ".join(marks)}">{calls}<td class="k">{strike:,.0f}</td>{puts}</tr>'
        )
    head = (
        "<tr><th>Call volume</th><th>Bid</th><th>Ask</th><th class='k'>Strike</th>"
        "<th>Bid</th><th>Ask</th><th>Put volume</th></tr>"
    )
    return f'<div class="wrap"><table class="t chain">{head}{"".join(body)}</table></div>'


stop_without_data()
data = load_once()
snapshot, options = data.snapshot, data.options
labels = expiry_labels(options)
max_age = load_config()["download"]["max_quote_age_minutes"]
if is_stale(snapshot["ts_utc"], snapshot["quote_ts"], snapshot["market_state"], max_age):
    notice(
        "The market is open, but Yahoo still shows old prices. This happens in the first half "
        "hour of trading. Restart the site after 16:00 Paris time for reliable results",
        "bad",
    )
elif snapshot["market_state"] != "REGULAR":
    notice(
        "US markets were closed at this download, so bid-ask spreads can be wide. For cleaner "
        "prices, start the site between about 16:00 and 22:00 Paris time on a US trading day"
    )

main, side = st.columns([7, 3])
with main:
    pick, count = st.columns([2, 1])
    with pick:
        label = expiry_picker(list(labels.unique()), labels.iloc[0])
    with count:
        rows = st.segmented_control("Strikes shown", [10, 20, 40], default=20, key="chain_rows")
    chain = options[labels == label]
    usable = chain[(chain["bid"] > 0) & (chain["ask"] > chain["bid"])]
    usable = usable.assign(mid=(usable["bid"] + usable["ask"]) / 2)

    with panel("Option chain", f"{len(usable):,} of {len(chain):,} quotes have a live bid and ask"):
        if usable.empty:
            notice("No live quotes for this expiry")
        else:
            st.html(option_chain(usable, snapshot["spot"], rows or 20))

    near = usable[(usable["strike"] / snapshot["spot"] - 1).abs() <= STRIKE_WINDOW]
    with panel("Call and put prices", f"Strikes within {STRIKE_WINDOW:.0%} of the index"):
        chart = new_chart("Strike", "Mid price (index points)", 280)
        for option_type, name, colour in [("C", "Calls", lead()), ("P", "Puts", partner())]:
            one = near[near["opt_type"] == option_type]
            add_line(chart, one["strike"], one["mid"], name, colour, ",.1f")
        mark(chart, snapshot["spot"], f"Index {snapshot['spot']:,.0f}")
        chart.update_xaxes(tickformat=",.0f")
        show(chart, "prices")

    with st.expander("All quotes for this expiry"):
        st.dataframe(
            usable[["contract_symbol", "strike", "opt_type", "bid", "ask", "mid", "volume"]],
            hide_index=True,
        )

with side:
    with panel("This download"):
        figures(
            [
                ("Option quotes", f"{len(options):,}"),
                ("Expiries", f"{labels.nunique()}"),
                ("Download", html.escape(snapshot["status"].capitalize())),
            ]
        )
    explain(
        "DATA",
        (
            "How to read it",
            "Option prices contain a forecast: how much the market expects the S&P 500 to move.\n\n"
            "A call gains value as its strike falls and a put as its strike rises. The two lines "
            "cross where the strike equals the **forward price**. The underlined row in the chain "
            "is the strike nearest the index.",
        ),
        (
            "Formula",
            "Put-call parity:\n\n$$C - P = DF\\,(F - K)$$\n\nWhen $K = F$ the right side is zero, "
            "so the call and the put cost the same. `SMILE` uses this to find the forward from "
            "option prices alone.",
        ),
    )
    with panel("How the project works"):
        table(
            pd.DataFrame(
                [
                    ("DATA", "What are options trading at?"),
                    ("OPT", "What is an option worth for a given volatility?"),
                    ("SMILE", "What volatility does each price imply?"),
                    ("SURF", "Is there one consistent curve through the points?"),
                    ("DESK", "How would a trader summarise the surface?"),
                    ("VRP", "Is implied volatility usually higher than what happens?"),
                    ("HEDGE", "What do you earn by selling options and hedging?"),
                ],
                columns=["Code", "Question it answers"],
            ),
            words=True,
        )
st.caption("Data from Yahoo Finance and FRED, for personal and educational use")

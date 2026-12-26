"""HEDGE: sell volatility, hedge it, and explain every point of profit and loss."""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from common import (
    explain,
    load_once,
    position_figures,
    position_market,
    position_value,
    surface_once,
)
from theme import (
    GAIN,
    LOSS,
    MUTED,
    TEXT,
    add_line,
    figures,
    lead,
    money,
    new_chart,
    notice,
    panel,
    partner,
    show,
    table,
    tone,
)

from vollab.attribution import gamma_theta_edge
from vollab.backtest import break_even_multiplier, performance, run_backtest
from vollab.config import load_config
from vollab.hedging import hedge_short_straddle, simulate_prices
from vollab.position import next_day_pnl
from vollab.surface import at_the_money_to_vix, measures_report, one_per_date

PATHS, STEPS_PER_DAY, DAYS = 5_000, 4, 21
RULES = {"Four times a day": 1, "Once a day": STEPS_PER_DAY, "Once a week": 5 * STEPS_PER_DAY}
PART_NAMES = {
    "theta": "Theta",
    "gamma": "Gamma",
    "vega": "Vega",
    "delta": "Delta left",
    "carry": "Interest",
    "costs": "Costs",
    "residual": "Unexplained",
}


def percent(value: float) -> str:
    """Show a fraction of the index as a signed percentage."""
    return f"{value * 100:+.2f}%"


@st.cache_data(show_spinner="Simulating")
def simulate(implied: float, realised: float) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Return total P&L and the formula's prediction per path, for each hedging rule."""
    dt = 1 / 252 / STEPS_PER_DAY
    rng = np.random.default_rng(42)
    spot = simulate_prices(100, realised, 0, dt, DAYS * STEPS_PER_DAY, PATHS, rng)
    results = {}
    for name, every in RULES.items():
        book = hedge_short_straddle(spot, np.full_like(spot, implied), 0, 0, dt, every=every)
        results[name] = (book.pnl.sum(axis=1), gamma_theta_edge(book, realised).sum(axis=1))
    return results


def simulation_tab() -> None:
    """Prove the method where the true volatility is known."""
    left, right = st.columns(2)
    implied = left.slider("Vol we sell at (implied, %)", 5, 60, 20, key="sim_implied") / 100
    realised = right.slider("Vol that then happens (%)", 5, 60, 15, key="sim_realised") / 100
    results = simulate(implied, realised)
    pnl, edge = results["Once a day"]
    with panel("One-month straddle, sold and hedged daily", f"{PATHS:,} simulated months"):
        figures(
            [
                ("Average profit", f"{pnl.mean():+.2f}", "index = 100", "key"),
                ("Formula predicts", f"{edge.mean():+.2f}"),
                ("Typical spread", f"± {pnl.std():.2f}"),
            ]
        )
        counts, edges = np.histogram(pnl, 50)
        centres = (edges[:-1] + edges[1:]) / 2
        chart = new_chart("Profit per straddle (index = 100)", "Simulated months", 280)
        chart.add_bar(
            x=centres,
            y=counts,
            marker={"color": [LOSS if c < 0 else GAIN for c in centres], "line": {"width": 0}},
            hovertemplate="About %{x:.2f}: %{y} months<extra></extra>",
        )
        chart.add_vline(x=0, line={"color": MUTED, "width": 1})
        chart.update_layout(bargap=0.08, hovermode="closest", margin={"t": 8})
        show(chart, "sim_chart")
    with panel("Why hedge more often?", "It shrinks the luck, not the average"):
        table(
            pd.DataFrame(
                [
                    {
                        "Hedge": name,
                        "Average profit": f"{total.mean():+.2f}",
                        "Typical spread": f"{total.std():.2f}",
                    }
                    for name, (total, _) in results.items()
                ]
            )
        )


def todays_ratio() -> float:
    """Return 30-day at-the-money vol divided by VIX, or NaN if either is missing."""
    data = load_once()
    slices = one_per_date(surface_once(False)[0]) if data.snapshot is not None else []
    if not slices:
        return float("nan")
    return at_the_money_to_vix(measures_report(slices), data.snapshot["vix"])


def history_tab() -> None:
    """Run the same engine on the S&P 500 since 1990."""
    data, settings = load_once(), load_config()["backtest"]
    index, vix = (data.history.get(t, pd.DataFrame()) for t in ("^GSPC", "^VIX"))
    if index.empty or vix.empty or data.bill_rate.empty:
        notice("The history for this test is not available. Restart the site to retry", "bad")
        return
    market = (index, vix, data.bill_rate)
    multiplier = st.slider(
        "Vol we sell at, as a fraction of VIX",
        0.70,
        1.00,
        settings["vix_multiplier"],
        0.05,
        key="hist_multiplier",
    )
    settings = settings | {"vix_multiplier": multiplier}
    result = run_backtest(*market, settings)
    trades = result.trades
    per_year = 252 / settings["days"]
    stats = performance(trades["pnl"], per_year)
    break_even, ratio = break_even_multiplier(*market, settings), todays_ratio()

    measured = (
        "" if np.isnan(ratio) else f"In this snapshot, at-the-money vol was {ratio:.2f} x VIX. "
    )
    notice(
        f"Do not trust the profit without the assumption. The strategy breaks even at "
        f"{break_even:.2f} x VIX. {measured}VIX includes expensive crash puts, so the "
        "at-the-money options sold here were probably cheaper than VIX suggests",
        "bad",
    )
    with panel(
        "One straddle every month, hedged daily",
        f"{len(trades)} trades, {trades['start'].iloc[0]:%b %Y} to {trades['end'].iloc[-1]:%b %Y}",
    ):
        figures(
            [
                ("Average trade", percent(stats["mean"]), "of the index", tone(stats["mean"])),
                ("Trades that won", f"{stats['hit_rate']:.0%}"),
                ("Sharpe ratio", f"{round(stats['sharpe'], 1) + 0:.1f}"),
                ("Worst trade", percent(stats["worst"]), "of the index", "loss"),
                ("Skewness", f"{stats['skewness']:.1f}"),
                ("Largest fall", f"{stats['max_drawdown']:.1%}", "of cumulative profit"),
            ]
        )
        growth = new_chart("", "Total (% of index)", 240)
        add_line(growth, trades["end"], trades["pnl"].cumsum() * 100, "Cumulative", lead(), ".1f")
        growth.update_layout(margin={"t": 8})
        show(growth, "growth")

    worst = trades.nsmallest(5, "pnl")
    left, right = st.columns(2)
    with left, panel("Where the profit comes from", "Average per trade, % of index"):
        averages = [trades[name].mean() * 100 for name in PART_NAMES]
        waterfall = go.Figure(
            go.Waterfall(
                x=[*PART_NAMES.values(), "Total"],
                y=[*averages, 0],
                measure=["relative"] * len(averages) + ["total"],
                text=[f"{v:+.2f}" for v in [*averages, sum(averages)]],
                textposition="outside",
                textfont={"color": TEXT, "size": 11},
                increasing={"marker": {"color": GAIN}},
                decreasing={"marker": {"color": LOSS}},
                totals={"marker": {"color": lead()}},
                connector={"line": {"color": MUTED, "width": 1}},
                hovertemplate="%{x}: %{text}%<extra></extra>",
            )
        )
        waterfall.update_layout(new_chart("", "", 340).layout)
        waterfall.update_layout(hovermode="closest", showlegend=False, margin={"t": 16})
        running = np.cumsum(averages)
        waterfall.update_yaxes(range=[min(0, running.min() - 0.3), running.max() * 1.15])
        show(waterfall, "waterfall")
    with right, panel("One trade, day by day", "Cumulative P&L, % of index"):
        choices = {
            f"{row.start:%d %b %Y}, {percent(row.pnl)}": place
            for place, row in pd.concat([worst, trades.tail(3)]).iterrows()
        }
        place = choices[
            st.selectbox("The five worst trades, then the three latest", choices, key="one_trade")
        ]
        daily = {name: values[place].cumsum() * 100 for name, values in result.parts.items()}
        story = new_chart("Trading days since the sale", "", 276)
        axis = np.arange(settings["days"] + 1)
        for name, colour, dash in [
            ("theta", lead(), "solid"),
            ("gamma", partner(), "solid"),
            ("vega", MUTED, "solid"),
        ]:
            add_line(story, axis, np.r_[0, daily[name]], PART_NAMES[name], colour, ".2f", dash=dash)
        total = np.r_[0, sum(daily.values())]
        add_line(story, axis, total, "Total", TEXT, ".2f", dash="dash")
        show(story, "story")

    rules = {
        "Every day": {},
        "Every week": {"every": 5},
        "Delta drifts by 0.10": {"band": 0.10},
        "Delta drifts by 0.20": {"band": 0.20},
    }
    rows = []
    for name, rule in rules.items():
        other = run_backtest(*market, settings, **rule).trades
        numbers = performance(other["pnl"], per_year)
        rows.append(
            {
                "Hedge": name,
                "Average": percent(numbers["mean"]),
                "Yearly vol": f"{numbers['volatility']:.1%}",
                "Worst": percent(numbers["worst"]),
                "Cost": percent(other["costs"].mean()),
            }
        )
    left, right = st.columns(2)
    with left, panel("Does the hedging rule matter?"):
        table(pd.DataFrame(rows))
    with right, panel("The five worst trades", "% of index"):
        shown = worst.assign(start=worst["start"].dt.strftime("%d\u00a0%b\u00a0%y"))
        shown = shown[["start", "implied", "pnl", "theta", "gamma", "vega", "residual"]].copy()
        for name in shown.columns[1:]:
            shown[name] = shown[name].map("{:.1%}".format)
        shown.columns = ["Sold on", "Vol", "Total", "Theta", "Gamma", "Vega", "Unexpl."]
        table(shown)
    with st.expander("Assumptions"):
        st.markdown(
            f"- Implied vol = {multiplier:.2f} x VIX, also when marking each day. VIX always looks "
            "30 days ahead, so it is a rough guide in an option's last days.\n"
            "- The option is always marked at one vol. A real smile would give a different vol as "
            "the index moves away from the strike.\n"
            f"- Dividend yield {settings['dividend_yield']:.1%}, constant. Interest from 3-month "
            "Treasury bills.\n"
            f"- Costs: {settings['option_half_spread']:.0%} of the premium at the sale, and "
            f"{settings['hedge_cost'] * 1e4:.0f} basis point on each hedge trade. Real costs jump "
            "in a crisis.\n"
            "- Time is counted in trading days, so weekends cost no theta."
        )


def position_tab() -> None:
    """Stress the user's own option over the next days."""
    position, value, market = st.session_state.profile.position, position_value(), position_market()
    if position is None or value is None:
        notice("Set a position first: type POS -1 7400 C MAR27, or open YOU")
        return
    with panel(str(position), "Whole position, in dollars"):
        position_figures(value)
    left, middle, right = st.columns(3)
    move = left.slider("Index move (%)", -10.0, 10.0, 0.0, 0.5, key="stress_move") / 100
    vol_change = middle.slider("Vol change (points)", -10, 20, 0, key="stress_vol") / 100
    longest = max(int(market["T"] * 365) - 1, 1)
    days = right.slider("Days that pass", 0, min(longest, 30), 1, key="stress_days")

    here = next_day_pnl(position, np.array([move]), vol_change, days, **market)
    moves = np.linspace(-0.10, 0.10, 161)
    everywhere = next_day_pnl(position, moves, vol_change, days, **market)
    hedged, unhedged = float(here["hedged"][0]), float(here["unhedged"][0])
    with panel("What if", "The hedge is set once, now, and not changed"):
        figures(
            [
                ("With a delta hedge", money(hedged), "", tone(hedged)),
                ("Without a hedge", money(unhedged), "", tone(unhedged)),
                (
                    "Hedge to hold",
                    f"{-value['delta']:+,.0f}",
                    "dollars per index point",
                ),
            ]
        )
        chart = new_chart("Index move (%)", "P&L (dollars)", 320)
        add_line(chart, moves * 100, everywhere["unhedged"], "No hedge", partner(), "$,.0f")
        add_line(chart, moves * 100, everywhere["hedged"], "Delta hedged", lead(), "$,.0f")
        chart.add_hline(y=0, line={"color": MUTED, "width": 1})
        chart.add_vline(x=move * 100, line={"color": TEXT, "width": 1, "dash": "dot"})
        chart.update_xaxes(ticksuffix="%")
        show(chart, "stress")
        st.caption(
            "One contract pays 100 dollars per index point. This is a what-if on the model, not a "
            "prediction, and it is not investment advice."
        )


main, side = st.columns([7, 3])
with main:
    proof, real, own = st.tabs(["On simulated prices", "Since 1990", "My position"])
    with proof:
        simulation_tab()
    with real:
        history_tab()
    with own:
        position_tab()

with side:
    explain(
        "HEDGE",
        (
            "How to read it",
            "A trader who sells options and hedges the delta is betting on one thing: that the "
            "index will move less than the price implied.\n\n"
            "**Simulated prices.** We invent the market, so we know the true volatility. Set both "
            "sliders to the same number and the average profit goes to about zero.\n\n"
            "**Since 1990.** Every 21 trading days we sell a one-month at-the-money straddle. Old "
            "option prices are not free, so we must **assume** the vol we sold at.\n\n"
            "**Theta against gamma.** Every day the seller collects theta. Every move in the "
            "index, up or down, costs gamma. What is left is mostly the gap between implied and "
            "realised variance.\n\n"
            "A vega loss does not come back as vega. If you hold to expiry, higher implied vol "
            "means more theta to collect. If you must close early, the loss is final.",
        ),
        (
            "Formula",
            "$$\\text{P\\&L} \\approx \\sum \\tfrac{1}{2}\\Gamma S^2(\\sigma_{imp}^2 - "
            "\\sigma_{real}^2)\\,dt$$\n\n**This is the heart of the project.** Once delta is "
            "hedged, the direction of the index no longer matters. You earn the difference "
            "between the variance you sold and the variance that happened, scaled by gamma.",
        ),
    )

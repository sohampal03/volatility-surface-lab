"""Page 7: sell a straddle, hedge it, and explain every point of profit and loss."""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from common import AQUA, BLUE, INK, MUTED, ORANGE, add_line, load_once, new_chart, surface_once

from vollab.attribution import gamma_theta_edge
from vollab.backtest import break_even_multiplier, performance, run_backtest
from vollab.config import load_config
from vollab.hedging import hedge_short_straddle, simulate_prices
from vollab.metrics import constant_maturity_vol
from vollab.surface import measures_report, one_per_date

PATHS, STEPS_PER_DAY, DAYS = 5_000, 4, 21
RULES = {"Four times a day": 1, "Once a day": STEPS_PER_DAY, "Once a week": 5 * STEPS_PER_DAY}
PART_NAMES = {
    "theta": "Theta (time passing)",
    "gamma": "Gamma (index moves)",
    "vega": "Vega (implied vol moves)",
    "delta": "Delta left unhedged",
    "carry": "Interest and dividends",
    "costs": "Trading costs",
    "residual": "Not explained",
}


def percent(value: float) -> str:
    """Show a fraction of the index as a signed percentage."""
    return f"{value * 100:+.2f}%"


@st.cache_data(show_spinner="Simulating...")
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
    st.write(
        "Here we invent the market, so we know the true volatility. We sell a one-month straddle "
        "(a call and a put at the same strike) with the index at 100, and hedge away the delta."
    )
    left, right = st.columns(2)
    implied = left.slider("Vol we sell at (implied, %)", 5, 60, 20) / 100
    realised = right.slider("Vol that then happens (realised, %)", 5, 60, 15) / 100
    results = simulate(implied, realised)
    pnl, edge = results["Once a day"]

    average_col, formula_col, range_col = st.columns(3)
    average_col.metric("Average profit", f"{pnl.mean():+.2f}")
    formula_col.metric("Formula predicts", f"{edge.mean():+.2f}")
    range_col.metric("Typical spread (±)", f"{pnl.std():.2f}")
    st.latex(
        r"\text{P\&L} \approx \sum \tfrac{1}{2}\,\Gamma S^2\,"
        r"(\sigma_{\text{implied}}^2 - \sigma_{\text{realised}}^2)\,dt"
    )
    st.markdown(
        "**This formula is the heart of the project.** Once delta is hedged, the direction of the "
        "index no longer matters. You earn the difference between the variance you sold and the "
        "variance that happened, scaled by gamma. Set both sliders to the same number: the "
        "average profit goes to about zero."
    )

    counts, edges = np.histogram(pnl, 50)
    chart = new_chart("Profit per straddle (index = 100)", "Number of simulated months", 340)
    chart.add_bar(
        x=(edges[:-1] + edges[1:]) / 2,
        y=counts,
        marker={"color": BLUE},
        hovertemplate="About %{x:.2f}: %{y} months<extra></extra>",
    )
    chart.add_vline(x=0, line={"color": MUTED, "width": 1})
    chart.update_layout(bargap=0.08, hovermode="closest")
    st.plotly_chart(chart, width="stretch")

    st.subheader("Why hedge more often?")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Hedge": name,
                    "Average profit": f"{total.mean():+.2f}",
                    "Typical spread (±)": f"{total.std():.2f}",
                }
                for name, (total, _) in results.items()
            ]
        ),
        hide_index=True,
    )
    st.write(
        "Hedging more often barely changes the average, but it shrinks the luck. In real markets "
        "each hedge costs money, so traders look for a balance."
    )


def todays_ratio() -> float:
    """Return today's 30-day at-the-money vol divided by VIX, or NaN if the days differ."""
    data = load_once()
    vix = data.history["^VIX"]
    if data.snapshot is None or vix.empty:
        return float("nan")
    quote_day = data.snapshot["quote_ts"].tz_convert("America/New_York").date()
    slices = one_per_date(surface_once(False)[0])
    if vix["date"].iloc[-1].date() != quote_day or not slices:
        return float("nan")
    report = measures_report(slices)
    return constant_maturity_vol(30, report["T"], report["atm_vol"]) * 100 / vix["close"].iloc[-1]


def history_tab() -> None:
    """Run the same engine on the S&P 500 since 1990."""
    data, settings = load_once(), load_config()["backtest"]
    index, vix = (data.history.get(t, pd.DataFrame()) for t in ("^GSPC", "^VIX"))
    if index.empty or vix.empty or data.bill_rate.empty:
        st.error("The history needed for this test is not available. Restart the site to retry.")
        return
    market = (index, vix, data.bill_rate)

    st.write(
        "Now the real index. Every 21 trading days we sell a one-month at-the-money straddle, "
        "hedge it daily and hold it to expiry. Old option prices are not free, so we must "
        "**assume** the vol we sold at, as a fraction of VIX."
    )
    multiplier = st.slider(
        "Vol we sell at, as a fraction of VIX", 0.70, 1.00, settings["vix_multiplier"], 0.05
    )
    settings = settings | {"vix_multiplier": multiplier}
    result = run_backtest(*market, settings)
    trades = result.trades
    per_year = 252 / settings["days"]
    stats = performance(trades["pnl"], per_year)

    columns = st.columns(4)
    columns[0].metric("Average trade", percent(stats["mean"]))
    columns[1].metric("Trades that won", f"{stats['hit_rate']:.0%}")
    columns[2].metric("Sharpe ratio", f"{stats['sharpe']:.1f}")
    columns[3].metric("Worst trade", percent(stats["worst"]))
    st.caption(
        f"{len(trades)} trades, {trades['start'].iloc[0]:%b %Y} to {trades['end'].iloc[-1]:%b %Y}. "
        "Profit is a percentage of the index level when each trade starts. "
        f"Skewness {stats['skewness']:.1f}, yearly volatility {stats['volatility']:.1%}, largest "
        f"fall in cumulative profit {stats['max_drawdown']:.1%}."
    )

    break_even, ratio = break_even_multiplier(*market, settings), todays_ratio()
    today = (
        "" if np.isnan(ratio) else f" At this launch, at-the-money vol was **{ratio:.2f} x VIX**."
    )
    st.warning(
        f"**Do not trust the profit without the assumption.** The strategy breaks even at "
        f"{break_even:.2f} x VIX.{today} VIX includes expensive crash puts, so the "
        "at-the-money options we sell here were probably cheaper than VIX suggests. A Sharpe ratio "
        "at 1.00 x VIX is too good to be true."
    )

    st.subheader("Cumulative profit")
    growth = new_chart("", "Sum of trade results (% of index)", 360)
    add_line(growth, trades["end"], trades["pnl"].cumsum() * 100, "Cumulative", BLUE, ".1f")
    st.plotly_chart(growth, width="stretch")

    st.subheader("Where the profit comes from")
    averages = [trades[name].mean() * 100 for name in PART_NAMES]
    waterfall = go.Figure(
        go.Waterfall(
            x=[*PART_NAMES.values(), "Total"],
            y=[*averages, 0],
            measure=["relative"] * len(averages) + ["total"],
            text=[f"{v:+.2f}" for v in [*averages, sum(averages)]],
            textposition="outside",
            textfont={"color": INK},
            increasing={"marker": {"color": BLUE}},
            decreasing={"marker": {"color": ORANGE}},
            totals={"marker": {"color": MUTED}},
            connector={"line": {"color": MUTED, "width": 1}},
            hovertemplate="%{x}: %{text}%<extra></extra>",
        )
    )
    waterfall.update_layout(new_chart("", "Average per trade (% of index)").layout)
    waterfall.update_layout(hovermode="closest", showlegend=False)
    running = np.cumsum(averages)
    waterfall.update_yaxes(range=[min(0, running.min() - 0.3), running.max() * 1.15])
    st.plotly_chart(waterfall, width="stretch")
    st.markdown(
        "**Theta against gamma.** Every day the seller collects theta. Every move in the index, up "
        "or down, costs gamma. What is left is mostly the gap between implied and realised "
        "variance. Vega nearly cancels on average, but it can be brutal within one trade."
    )

    st.subheader("One trade, day by day")
    worst = trades.nsmallest(5, "pnl")
    choices = {
        f"{row.start:%d %b %Y}: {percent(row.pnl)}": position
        for position, row in pd.concat([worst, trades.tail(3)]).iterrows()
    }
    position = choices[st.selectbox("The five worst trades, then the three latest", choices)]
    daily = {name: values[position].cumsum() * 100 for name, values in result.parts.items()}
    story = new_chart("Trading days since the sale", "Cumulative P&L (% of index)")
    day_axis = np.arange(settings["days"] + 1)
    for name, colour in [("theta", BLUE), ("gamma", ORANGE), ("vega", AQUA)]:
        add_line(story, day_axis, np.r_[0, daily[name]], PART_NAMES[name], colour, ".2f")
    add_line(story, day_axis, np.r_[0, sum(daily.values())], "Total", INK, ".2f")
    st.plotly_chart(story, width="stretch")
    st.caption(
        f"Not explained by the Greeks in this trade: {daily['residual'][-1]:+.2f}%. This part is "
        "large when the index jumps, because the Greeks describe small moves. A vega loss does not "
        "come back as vega. If you hold to expiry, higher implied vol means more theta to collect "
        "on the remaining days. If you must close early or post margin, the loss is final."
    )

    st.subheader("Does the hedging rule matter?")
    rules = {
        "Every day": {},
        "Every week": {"every": 5},
        "When delta drifts by 0.10": {"band": 0.10},
        "When delta drifts by 0.20": {"band": 0.20},
    }
    rows = []
    for name, rule in rules.items():
        other = run_backtest(*market, settings, **rule).trades
        numbers = performance(other["pnl"], per_year)
        rows.append(
            {
                "Hedge": name,
                "Average trade": percent(numbers["mean"]),
                "Yearly volatility": f"{numbers['volatility']:.1%}",
                "Worst trade": percent(numbers["worst"]),
                "Average cost": percent(other["costs"].mean()),
            }
        )
    st.dataframe(pd.DataFrame(rows), hide_index=True)

    with st.expander("The five worst trades"):
        table = worst.assign(start=worst["start"].dt.strftime("%d %b %Y"))
        shown = table[["start", "implied", "pnl", "theta", "gamma", "vega", "residual"]].copy()
        for name in shown.columns[1:]:
            shown[name] = shown[name].map("{:.1%}".format)
        shown.columns = ["Sold on", "Implied vol", "Total", "Theta", "Gamma", "Vega", "Unexplained"]
        st.dataframe(shown, hide_index=True)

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


st.title("Step 7: sell volatility and hedge it")
st.write(
    "A trader who sells options and hedges the delta is betting on one thing: that the index will "
    "move less than the price implied. First we prove the method, then we test it on history."
)
proof, real = st.tabs(["Prove it on simulated prices", "Test it since 1990"])
with proof:
    simulation_tab()
with real:
    history_tab()

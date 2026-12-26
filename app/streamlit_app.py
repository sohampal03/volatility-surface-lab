"""The vollab website. Run with: streamlit run app/streamlit_app.py"""

import html
import logging

import streamlit as st
from common import (
    downloaded_expiries,
    load_once,
    position_value,
    set_position,
    start_profile,
    surface_once,
)
from theme import apply_style, money, notice, share_accent, tone

from vollab.commands import PAGES, parse
from vollab.metrics import constant_maturity_vol
from vollab.surface import measures_report, one_per_date

logging.basicConfig(level=logging.INFO)
st.set_page_config(page_title="vollab", layout="wide")

FILES = {
    "DATA": "data",
    "OPT": "pricing",
    "SMILE": "smile",
    "SURF": "surface",
    "DESK": "measures",
    "VRP": "premium",
    "HEDGE": "hedging",
    "YOU": "you",
}
QUESTIONS = {
    "DATA": "What are options trading at?",
    "OPT": "What is an option worth?",
    "SMILE": "What volatility does each price imply?",
    "SURF": "Is there one consistent surface?",
    "DESK": "How does a trader sum it up?",
    "VRP": "Is implied volatility usually too high?",
    "HEDGE": "What does selling volatility earn?",
    "YOU": "Name, display and position",
}
# "/" opens the command line, and the wheel always scrolls the page, even over a 3D chart.
KEYS = """<script>
if (!window.vollabSlash) {
  window.vollabSlash = true;
  document.addEventListener("keydown", (event) => {
    const typing = /INPUT|TEXTAREA/.test(document.activeElement.tagName);
    if (event.key === "/" && !typing) {
      event.preventDefault();
      document.querySelector(".st-key-cmd input")?.focus();
    }
  });
  document.addEventListener("wheel", (event) => {
    if (event.target.closest?.(".js-plotly-plot")) event.stopImmediatePropagation();
  }, { capture: true, passive: true });
}
</script>"""


def run_command() -> None:
    """Carry out what was typed on the command line, then clear it."""
    text = st.session_state.cmd
    st.session_state.cmd = None
    if not text:
        return
    command = parse(text, downloaded_expiries())
    st.session_state.cmd_error = command.error
    if command.position:
        set_position(command.position)
    if command.clear_position:
        set_position(None)
    if command.expiry:
        st.session_state.expiry = command.expiry
    if command.page:
        st.session_state.goto = command.page


def command_line() -> None:
    entries = [f"{code}  {name}" for code, name in PAGES.items()]
    for label in downloaded_expiries():
        day, month, year, root = label.replace("(", "").replace(")", "").split()
        entries.append(f"SMILE {day}{month.upper()}{year[2:]} {root}")
    entries.append("POS CLEAR  Remove my position")
    st.selectbox(
        "Command",
        entries,
        index=None,
        key="cmd",
        on_change=run_command,
        accept_new_options=True,
        placeholder="Press / and type a code: SURF, SMILE MAR27, POS -1 7400 C MAR27",
        label_visibility="collapsed",
    )
    if st.session_state.get("cmd_error"):
        notice(st.session_state.pop("cmd_error"), "bad")


def ticker() -> None:
    """Show the market line at the top of every page."""
    data, name = load_once(), st.session_state.profile.name
    items = []
    if data.snapshot is not None:
        snapshot = data.snapshot
        spot, paris = snapshot["spot"], snapshot["quote_ts"].tz_convert("Europe/Paris")
        day = snapshot["quote_ts"].tz_convert("America/New_York").date()
        index = data.history["^GSPC"]
        before = index[index["date"].dt.date < day] if len(index) else index
        change = ""
        if len(before):
            # Name the day, because Yahoo's history sometimes lacks the most recent one.
            move, since = spot / before["close"].iloc[-1] - 1, before["date"].iloc[-1]
            change = f' <span class="{tone(move)}">{move:+.2%} since {since:%d %b} close</span>'
        items.append(f"<span>S&P 500<b>{spot:,.2f}</b>{change}</span>")
        if snapshot["vix"] == snapshot["vix"]:
            items.append(f"<span>VIX<b>{snapshot['vix']:.2f}</b></span>")
        slices = one_per_date(surface_once(False)[0])
        if slices:
            report = measures_report(slices)
            vol = constant_maturity_vol(30, report["T"], report["atm_vol"])
            if vol == vol:
                items.append(f"<span>30-day vol<b>{vol:.1%}</b></span>")
        state = "during trading" if snapshot["market_state"] == "REGULAR" else "market closed"
        items.append(f"<span>Quotes<b>{paris:%d %b %H:%M}</b> Paris, {state}</span>")
    items.append(f'<span class="end">{html.escape(name)}</span>')
    st.html(f'<div class="ticker">{"".join(items)}</div>')


def position_strip() -> None:
    """Show the user's position under the command line on every page."""
    position = st.session_state.profile.position
    if position is None:
        st.html(
            '<div class="strip"><strong>No position yet</strong><span>Type POS -1 7400 C MAR27, '
            "click a dot on SMILE, or open YOU</span></div>"
        )
        return
    value = position_value()
    if value is None:
        detail = "<span>This expiry is not in the current download, so it cannot be valued</span>"
    else:
        cells = [
            ("Vol", f"{value['vol']:.1%}", ""),
            ("Price", f"{value['price']:,.1f}", ""),
            ("Delta", money(value["delta"]) + " per point", ""),
            ("Vega", money(value["vega"]) + " per vol point", ""),
            ("Theta", money(value["theta"]) + " per day", tone(value["theta"])),
        ]
        detail = "".join(f'<span>{n}<b class="{t}">{v}</b></span>' for n, v, t in cells)
    st.html(f'<div class="strip"><strong>{html.escape(str(position))}</strong>{detail}</div>')


start_profile()
apply_style()
pages = {
    code: st.Page(f"views/{file}.py", title=PAGES[code], default=code == "DATA")
    for code, file in FILES.items()
}
current = st.navigation(list(pages.values()), position="hidden")
share_accent()
if "goto" in st.session_state:
    st.switch_page(pages[st.session_state.pop("goto")])
code = next(c for c, page in pages.items() if page.title == current.title)

with st.sidebar:
    st.html('<div class="brand">vollab<i></i></div>')
    for name, page in pages.items():
        st.page_link(page, label=f"`{name}` {PAGES[name]}")
    st.html(
        '<div class="side-note">Press / to jump anywhere. Data is downloaded once, when '
        "the site starts</div>"
    )

ticker()
command_line()
for problem in load_once().problems:
    notice(problem)
position_strip()
st.html(
    f'<div class="title"><code>{code}</code><h1>{PAGES[code]}</h1>'
    f"<span>{QUESTIONS[code]}</span></div>"
)
st.html(KEYS, unsafe_allow_javascript=True)
current.run()

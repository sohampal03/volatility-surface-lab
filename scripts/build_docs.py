"""Recompute every figure and number in the README.

Run: .venv/bin/python scripts/build_docs.py

Uses only data saved by the last website launch, and downloads nothing. The text
between ``<!-- computed:NAME -->`` and ``<!-- end -->`` is replaced. Everything else is
written by hand and left alone.
"""

import logging
import re
import subprocess
import sys

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from vollab.config import PROJECT_ROOT, load_config
from vollab.data.yahoo import is_stale
from vollab.plots import FIGURES
from vollab.report import Report, build_report
from vollab.surface import calendar_report

log = logging.getLogger("build_docs")


def count_tests() -> int:
    """Ask pytest how many tests there are."""
    command = [sys.executable, "-m", "pytest", "--collect-only", "-q"]
    output = subprocess.run(
        command, cwd=PROJECT_ROOT, capture_output=True, text=True, check=True
    ).stdout
    return int(re.search(r"(\d+) tests? collected", output)[1])


def results_table(r: Report) -> str:
    """Return the main README results table."""
    snapshot, proof = r.data.snapshot, r.proof
    calendar = calendar_report(r.all_slices)
    low = proof[np.isclose(proof["realised"], 0.15)].iloc[0]
    month = r.measures.loc[(r.measures["days"] - 30).abs().idxmin()]
    at_80 = r.by_multiplier[np.isclose(r.by_multiplier["multiplier"], 0.80)].iloc[0]
    errors = [s.fit.rmse * 100 for s in r.all_slices]
    market = "open" if snapshot["market_state"] == "REGULAR" else "closed"
    rows = [
        ("Quotes used", f"{len(r.analysis.points):,} of {len(r.data.options):,}"),
        (
            "Smiles fitted",
            f"{len(r.all_slices)}, typical miss {min(errors):.2f} to {max(errors):.2f} vol points",
        ),
        (
            "Smiles with butterfly arbitrage inside the quotes",
            f"{sum(s.worst_g_inside < 0 for s in r.all_slices)}",
        ),
        (
            "Neighbouring expiries failing the calendar check",
            f"{(calendar['gap'] < 0).sum()} of {len(calendar)}",
        ),
        ("30-day at-the-money vol", f"{r.atm_30:.1%}"),
        (
            f"25-delta risk reversal, {month['days']:.0f} days",
            f"{month['rr25'] * 100:+.1f} vol points",
        ),
        ("30-day vol of the whole smile (VIX method)", f"{r.whole_smile_30:.1%}"),
        (
            "VIX at the same time",
            "not available" if np.isnan(snapshot["vix"]) else f"{snapshot['vix']:.1f}",
        ),
        (
            "Average premium, VIX minus realised vol",
            f"{r.premium['mean'] * 100:+.1f} vol points over {r.premium['count']} months",
        ),
        ("Months when volatility sellers won", f"{r.premium['share_positive']:.0%}"),
        ("Worst month", f"{r.premium['worst'] * 100:+.1f} vol points"),
        (
            "Simulated hedged profit, selling 20% vol when 15% happens",
            f"{low['simulated']:.2f}, formula {low['formula']:.2f}",
        ),
        ("Backtest Sharpe ratio if options are sold at VIX", f"{r.results['sharpe']:.1f}"),
        ("Backtest Sharpe ratio if sold at 0.80 x VIX", f"{round(at_80['sharpe'], 1) + 0:.1f}"),
        ("Break-even option vol", f"{r.break_even:.2f} x VIX"),
        (
            "At-the-money vol measured in this snapshot",
            "not available" if np.isnan(r.atm_to_vix) else f"{r.atm_to_vix:.2f} x VIX",
        ),
    ]
    table = "\n".join(f"| {name} | {value} |" for name, value in rows)
    return (
        f"Option data from {snapshot['quote_ts']:%d %B %Y}, downloaded while the US market was "
        f"{market}.\nHistory from {r.months['date'].iloc[0]:%B %Y} to "
        f"{r.months['end'].iloc[-1]:%B %Y}.\n\n| Result | Value |\n|---|---|\n{table}"
    )


def fill(text: str, blocks: dict[str, str]) -> str:
    """Replace every computed block. Fail loudly if a document asks for an unknown one."""

    def replace(match: re.Match) -> str:
        return f"<!-- computed:{match[1]} -->\n{blocks[match[1]]}\n<!-- end -->"

    return re.sub(r"<!-- computed:(\w+) -->.*?<!-- end -->", replace, text, flags=re.DOTALL)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    config = load_config()
    report = build_report(config)
    snapshot, max_age = report.data.snapshot, config["download"]["max_quote_age_minutes"]
    if is_stale(snapshot["ts_utc"], snapshot["quote_ts"], snapshot["market_state"], max_age):
        raise SystemExit("The last quotes were out of date. Restart the website, then try again.")
    folder = PROJECT_ROOT / "docs" / "figures"
    folder.mkdir(parents=True, exist_ok=True)
    for name, draw in FIGURES.items():
        figure = draw(report)
        figure.savefig(folder / f"{name}.png", dpi=150, facecolor=figure.get_facecolor())
        plt.close(figure)
        log.info("Saved docs/figures/%s.png", name)

    blocks = {
        "results": results_table(report),
        "tests": f"{count_tests()} tests cover the maths, the data handling and the reports.",
    }
    path = PROJECT_ROOT / "README.md"
    path.write_text(fill(path.read_text(), blocks))
    log.info("Updated README.md")


if __name__ == "__main__":
    main()

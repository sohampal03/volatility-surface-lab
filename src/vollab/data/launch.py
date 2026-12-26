"""The one data step: runs when the website launches, and at no other time."""

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

import pandas as pd

from vollab.data import fred, storage, yahoo

log = logging.getLogger(__name__)

BILL_SERIES = "DTB3"  # the 3-month Treasury bill, used to finance the hedging backtest


@dataclass
class LaunchData:
    """What the website shows, plus a plain message for anything that failed."""

    snapshot: dict[str, Any] | None
    options: pd.DataFrame
    yields: dict[str, float]
    history: dict[str, pd.DataFrame]
    bill_rate: pd.DataFrame
    problems: list[str]


def refresh(config: dict[str, Any]) -> LaunchData:
    """Download, save, then read back the newest good data.

    A failed download adds a message to ``problems``, and the last saved data is used.
    """
    download, history = config["download"], config["history"]
    jobs: dict[str, Callable[[], Any]] = {
        "option chain": lambda: yahoo.fetch_snapshot(config["options"], download),
        "Treasury rates": lambda: fred.fetch_rates(
            history["fred_series"], history["start"], download
        ),
    }
    for ticker in history["tickers"]:
        jobs[f"{ticker} history"] = lambda t=ticker: yahoo.fetch_daily(
            t, history["start"], download
        )

    results, problems = {}, []
    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futures = {name: pool.submit(job) for name, job in jobs.items()}
        for name, future in futures.items():
            try:
                results[name] = future.result()
            except Exception as error:
                log.error("Download of %s failed: %s", name, error)
                problems.append(f"Could not download the {name}: {error}")

    with storage.connect(config["database"]) as db:
        for name, result in results.items():
            if name == "option chain":
                storage.save_snapshot(db, result)
                if result.failed:
                    problems.append(f"Some expiries failed: {', '.join(result.failed)}")
            else:
                table = "rates_daily" if name == "Treasury rates" else "underlying_daily"
                storage.save_history(db, table, result)

    return read_saved(config, problems)


def read_saved(config: dict[str, Any], problems: list[str] | None = None) -> LaunchData:
    """Read the newest good data that is already saved. Downloads nothing.

    If the last download was not usable, an older one is returned and ``problems`` says so.
    """
    problems = list(problems or [])
    with storage.connect(config["database"]) as db:
        latest = storage.latest_snapshot(db, config["download"]["min_usable_share"])
        snapshot, options = latest if latest else (None, pd.DataFrame())
        if snapshot and snapshot["snapshot_id"] != storage.newest_download(db):
            quote_day = snapshot["quote_ts"].tz_convert("Europe/Paris")
            problems.append(
                "The last download had too few live quotes, which is normal outside US market "
                f"hours. Showing the quotes from {quote_day:%d %b, %H:%M} Paris time instead."
            )
        return LaunchData(
            snapshot=snapshot,
            options=options,
            yields=storage.latest_yields(db),
            history={t: storage.load_daily(db, t) for t in config["history"]["tickers"]},
            bill_rate=storage.load_rate(db, BILL_SERIES),
            problems=problems,
        )

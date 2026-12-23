"""Download S&P 500 option chains and index history from Yahoo Finance."""

import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any, TypeVar
from zoneinfo import ZoneInfo

import pandas as pd
import yfinance as yf

log = logging.getLogger(__name__)
T = TypeVar("T")

NEW_YORK = ZoneInfo("America/New_York")
# Settlement time (hour, minute) in New York for each option family.
SETTLEMENT = {"SPX": (9, 30), "SPXO": (9, 30), "SPXW": (16, 0)}
SYMBOL = re.compile(r"^(?P<root>[A-Z]+)(?P<expiry>\d{6})(?P<type>[CP])\d{8}$")

COLUMNS = {
    "contractSymbol": "contract_symbol",
    "strike": "strike",
    "bid": "bid",
    "ask": "ask",
    "lastPrice": "last",
    "volume": "volume",
    "openInterest": "open_interest",
    "impliedVolatility": "yahoo_iv",
    "lastTradeDate": "last_trade_ts",
}


@dataclass
class Snapshot:
    """One download of the option chain.

    ``status`` is "complete", or "partial" if any requested expiry failed.
    ``quote_ts`` is when the index price was set. After the close it is earlier
    than ``ts_utc``, the moment of download. ``vix`` is its latest level on the quote day, or NaN.
    """

    ts_utc: datetime
    underlying: str
    spot: float
    quote_ts: datetime
    market_state: str
    options: pd.DataFrame
    failed: list[str] = field(default_factory=list)
    vix: float = float("nan")

    @property
    def status(self) -> str:
        return "partial" if self.failed else "complete"


def retry(action: Callable[[], T], attempts: int, backoff_seconds: float) -> T:
    """Run ``action``, waiting twice as long after each failure."""
    for attempt in range(1, attempts + 1):
        try:
            return action()
        except Exception as error:
            log.warning("Attempt %d of %d failed: %s", attempt, attempts, error)
            if attempt == attempts:
                raise
            time.sleep(backoff_seconds * 2 ** (attempt - 1))
    raise ValueError("attempts must be at least 1")


def choose_expiries(
    listed: list[str], today: date, target_days: list[int], min_days: int
) -> list[str]:
    """Pick the listed expiry nearest to each target number of days."""
    days = {e: (date.fromisoformat(e) - today).days for e in listed}
    eligible = [e for e in listed if days[e] >= min_days]
    if not eligible:
        return []
    return sorted({min(eligible, key=lambda e: abs(days[e] - t)) for t in target_days})


def parse_symbol(symbol: str) -> tuple[str, date, str]:
    """Split an option symbol into root, expiry and type ("C" or "P")."""
    match = SYMBOL.match(symbol)
    if match is None:
        raise ValueError(f"Unrecognised option symbol: {symbol}")
    return match["root"], datetime.strptime(match["expiry"], "%y%m%d").date(), match["type"]


def expiry_time(root: str, expiry: date) -> datetime:
    """Return the settlement time in UTC.

    SPX (monthly) and SPXO (weekly) settle on the morning open, 09:30 New York.
    SPXW settles on the afternoon close, 16:00 New York.
    An unknown root raises an error, so a settlement time is never guessed.
    """
    if root not in SETTLEMENT:
        raise ValueError(f"Unknown settlement time for root {root}")
    hour, minute = SETTLEMENT[root]
    local = datetime(expiry.year, expiry.month, expiry.day, hour, minute, tzinfo=NEW_YORK)
    return local.astimezone(UTC)


def tidy_chain(calls: pd.DataFrame, puts: pd.DataFrame) -> pd.DataFrame:
    """Stack calls and puts into one table with our column names. Drops no rows."""
    chain = pd.concat([calls, puts], ignore_index=True)[list(COLUMNS)].rename(columns=COLUMNS)
    parsed = [parse_symbol(s) for s in chain["contract_symbol"]]
    chain.insert(1, "root", [p[0] for p in parsed])
    chain.insert(2, "expiry", [p[1] for p in parsed])
    chain.insert(3, "opt_type", [p[2] for p in parsed])
    return chain


def fetch_snapshot(options_config: dict[str, Any], download: dict[str, Any]) -> Snapshot:
    """Download the chosen expiries. Failed ones are listed, never hidden.

    Raises
    ------
    RuntimeError
        If no expiry could be downloaded.
    """
    ticker = yf.Ticker(options_config["ticker"])
    attempts, backoff = download["attempts"], download["backoff_seconds"]
    now = datetime.now(UTC)

    listed = list(retry(lambda: ticker.options, attempts, backoff))
    chosen = choose_expiries(
        listed,
        now.astimezone(NEW_YORK).date(),
        options_config["target_days"],
        options_config["min_days"],
    )

    tables, failed, quote = [], [], None
    for expiry in chosen:
        try:
            chain = retry(lambda e=expiry: ticker.option_chain(e), attempts, backoff)
            table = tidy_chain(chain.calls, chain.puts)
            if table.empty:
                raise ValueError("Yahoo returned an empty chain")
            tables.append(table)
            quote = quote or chain.underlying
        except Exception as error:
            log.error("Expiry %s could not be downloaded: %s", expiry, error)
            failed.append(expiry)
        time.sleep(download["pause_seconds"])

    if not tables or not quote:
        raise RuntimeError("Yahoo returned no option data")

    quote_ts = datetime.fromtimestamp(quote["regularMarketTime"], UTC)
    return Snapshot(
        ts_utc=now,
        underlying=options_config["ticker"],
        spot=float(quote["regularMarketPrice"]),
        quote_ts=quote_ts,
        market_state=quote.get("marketState", "UNKNOWN"),
        options=pd.concat(tables, ignore_index=True),
        failed=failed,
        vix=fetch_vix(quote_ts, download),
    )


def fetch_vix(quote_ts: datetime, download: dict[str, Any]) -> float:
    """Return the latest VIX level on the day of the option quotes, or NaN if there is none.

    During the day this is the live level, so it can be compared with live option prices.
    """

    def action() -> pd.DataFrame:
        return yf.Ticker("^VIX").history(period="5d", timeout=download["timeout_seconds"])

    try:
        recent = retry(action, download["attempts"], download["backoff_seconds"])
    except Exception as error:
        log.error("VIX could not be downloaded: %s", error)
        return float("nan")
    same_day = recent[recent.index.date == quote_ts.astimezone(NEW_YORK).date()]
    return float("nan") if same_day.empty else float(same_day["Close"].iloc[-1])


def is_stale(ts_utc: datetime, quote_ts: datetime, market_state: str, max_minutes: float) -> bool:
    """Return True if the market was open but the quotes were older than ``max_minutes``.

    This happens just after the open, when Yahoo still shows the previous day.
    """
    return market_state == "REGULAR" and ts_utc - quote_ts > timedelta(minutes=max_minutes)


def fetch_daily(ticker: str, start: str, download: dict[str, Any]) -> pd.DataFrame:
    """Download daily prices for one index. An unfinished day is left out."""

    def action() -> pd.DataFrame:
        history = yf.Ticker(ticker).history(
            start=start, auto_adjust=False, timeout=download["timeout_seconds"]
        )
        if history.empty:
            raise ValueError(f"Yahoo returned no history for {ticker}")
        return history

    history = retry(action, download["attempts"], download["backoff_seconds"])
    daily = pd.DataFrame(
        {
            "underlying": ticker,
            "date": history.index.date,
            "open": history["Open"].to_numpy(),
            "high": history["High"].to_numpy(),
            "low": history["Low"].to_numpy(),
            "close": history["Close"].to_numpy(),
            "adj_close": history["Adj Close"].to_numpy(),
            "volume": history["Volume"].to_numpy(),
        }
    )
    return daily[daily["date"] <= last_finished_day(datetime.now(UTC))].reset_index(drop=True)


def last_finished_day(now: datetime) -> date:
    """Return the latest calendar day whose New York session is over (after 17:00)."""
    local = now.astimezone(NEW_YORK)
    return local.date() if local.hour >= 17 else local.date() - timedelta(days=1)

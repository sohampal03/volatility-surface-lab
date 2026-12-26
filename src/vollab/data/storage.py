"""Save and load data in one DuckDB file. Raw snapshots are only ever added."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import duckdb
import pandas as pd

from vollab.data.yahoo import Snapshot

SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots (
    snapshot_id VARCHAR PRIMARY KEY, ts_utc TIMESTAMPTZ, underlying VARCHAR, spot DOUBLE,
    quote_ts TIMESTAMPTZ, market_state VARCHAR, n_expiries INTEGER, status VARCHAR, notes VARCHAR,
    vix DOUBLE
);
ALTER TABLE snapshots ADD COLUMN IF NOT EXISTS vix DOUBLE;
CREATE TABLE IF NOT EXISTS raw_options (
    snapshot_id VARCHAR, contract_symbol VARCHAR, root VARCHAR, expiry DATE, opt_type VARCHAR,
    strike DOUBLE, bid DOUBLE, ask DOUBLE, last DOUBLE, volume DOUBLE, open_interest DOUBLE,
    yahoo_iv DOUBLE, last_trade_ts TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS underlying_daily (
    underlying VARCHAR, date DATE, open DOUBLE, high DOUBLE, low DOUBLE, close DOUBLE,
    adj_close DOUBLE, volume DOUBLE, PRIMARY KEY (underlying, date)
);
CREATE TABLE IF NOT EXISTS rates_daily (
    date DATE, series VARCHAR, value DOUBLE, PRIMARY KEY (date, series)
);
"""


@contextmanager
def connect(path: Path) -> Iterator[duckdb.DuckDBPyConnection]:
    """Open the database, creating it if needed, and always close it afterwards."""
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = duckdb.connect(str(path))
    try:
        connection.execute("SET TimeZone = 'UTC'")
        connection.execute(SCHEMA)
        yield connection
    finally:
        connection.close()


def save_snapshot(db: duckdb.DuckDBPyConnection, snapshot: Snapshot) -> str:
    """Add one snapshot. Header and quotes are saved together or not at all."""
    snapshot_id = snapshot.ts_utc.strftime("%Y%m%dT%H%M%S%fZ")
    notes = f"failed expiries: {', '.join(snapshot.failed)}" if snapshot.failed else ""
    rows = snapshot.options.assign(snapshot_id=snapshot_id)
    db.register("new_rows", rows)
    db.begin()
    try:
        db.execute(
            "INSERT INTO snapshots VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                snapshot_id,
                snapshot.ts_utc,
                snapshot.underlying,
                snapshot.spot,
                snapshot.quote_ts,
                snapshot.market_state,
                rows["expiry"].nunique(),
                snapshot.status,
                notes,
                snapshot.vix,
            ],
        )
        db.execute("INSERT INTO raw_options BY NAME SELECT * FROM new_rows")
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.unregister("new_rows")
    return snapshot_id


def save_history(db: duckdb.DuckDBPyConnection, table: str, rows: pd.DataFrame) -> None:
    """Add daily rows, updating any day that is already stored."""
    if table not in ("underlying_daily", "rates_daily"):
        raise ValueError(f"Not a history table: {table}")
    db.register("new_rows", rows)
    db.execute(f"INSERT OR REPLACE INTO {table} BY NAME SELECT * FROM new_rows")
    db.unregister("new_rows")


def latest_snapshot(
    db: duckdb.DuckDBPyConnection, min_usable_share: float = 0.0
) -> tuple[dict, pd.DataFrame] | None:
    """Return the newest snapshot that is worth showing.

    A snapshot is preferred if at least ``min_usable_share`` of its quotes have a live bid and
    ask. After hours Yahoo can return a full chain with almost no bids, which cannot be analysed.
    Next, complete downloads are preferred to partial ones. Then the newest wins.
    """
    header = db.execute(
        """
        SELECT s.* FROM snapshots s
        JOIN (SELECT snapshot_id, avg((bid > 0 AND ask > bid)::INT) AS usable
              FROM raw_options GROUP BY snapshot_id) USING (snapshot_id)
        ORDER BY (usable >= ?) DESC, (status = 'complete') DESC, ts_utc DESC LIMIT 1
        """,
        [min_usable_share],
    ).df()
    if header.empty:
        return None
    info = header.iloc[0].to_dict()
    options = db.execute(
        "SELECT * EXCLUDE (snapshot_id) FROM raw_options WHERE snapshot_id = ? "
        "ORDER BY expiry, root, opt_type, strike",
        [info["snapshot_id"]],
    ).df()
    return info, options


def load_daily(db: duckdb.DuckDBPyConnection, underlying: str) -> pd.DataFrame:
    """Return the stored daily prices for one index, oldest first."""
    return db.execute(
        "SELECT * FROM underlying_daily WHERE underlying = ? ORDER BY date", [underlying]
    ).df()


def latest_yields(db: duckdb.DuckDBPyConnection) -> dict[str, float]:
    """Return the most recent value of each Treasury series, in percent."""
    rows = db.execute("SELECT series, arg_max(value, date) FROM rates_daily GROUP BY series")
    return dict(rows.fetchall())


def load_rate(db: duckdb.DuckDBPyConnection, series: str) -> pd.DataFrame:
    """Return the stored history of one rate, in percent, oldest first."""
    return db.execute(
        "SELECT date, value FROM rates_daily WHERE series = ? ORDER BY date", [series]
    ).df()


def newest_download(db: duckdb.DuckDBPyConnection) -> str | None:
    """Return the id of the most recent download, usable or not."""
    row = db.execute("SELECT max(snapshot_id) FROM snapshots").fetchone()
    return row[0] if row else None

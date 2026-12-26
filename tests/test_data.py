"""Data-layer tests. The network is always replaced by small made-up data."""

import io
from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from vollab.config import load_config
from vollab.data import fred, launch, storage, yahoo

FIXTURES = Path(__file__).parent / "fixtures"
FAST = {
    "attempts": 2,
    "backoff_seconds": 0,
    "pause_seconds": 0,
    "timeout_seconds": 1,
    "min_usable_share": 0.5,
}
QUOTE_SECONDS = 1799074800
OPTIONS = {"ticker": "^SPX", "target_days": [7, 30], "min_days": 5}


@pytest.fixture
def raw_chain():
    chain = pd.read_csv(FIXTURES / "chain.csv", parse_dates=["lastTradeDate"])
    is_call = chain["contractSymbol"].str.contains("C0")
    return SimpleNamespace(
        calls=chain[is_call],
        puts=chain[~is_call],
        underlying={
            "regularMarketPrice": 101.5,
            "regularMarketTime": QUOTE_SECONDS,
            "marketState": "CLOSED",
        },
    )


@pytest.fixture
def snapshot(raw_chain):
    return yahoo.Snapshot(
        ts_utc=datetime(2027, 1, 4, 16, tzinfo=UTC),
        underlying="^SPX",
        spot=101.5,
        quote_ts=datetime(2027, 1, 4, 15, tzinfo=UTC),
        market_state="REGULAR",
        options=yahoo.tidy_chain(raw_chain.calls, raw_chain.puts),
    )


class FakeTicker:
    """Stands in for yfinance.Ticker. Expiries in ``broken`` always fail."""

    chain = None
    broken: tuple[str, ...] = ()
    vix = 17.5

    def __init__(self, symbol):
        today = pd.Timestamp.now(tz="America/New_York").normalize()
        self.options = [str((today + pd.Timedelta(days=d)).date()) for d in (1, 7, 30)]

    def history(self, **options):
        today = pd.Timestamp.fromtimestamp(QUOTE_SECONDS, tz="America/New_York").normalize()
        return pd.DataFrame({"Close": [15.0, self.vix]}, [today - pd.Timedelta(days=1), today])

    def option_chain(self, expiry):
        if expiry in self.broken:
            raise ConnectionError("no answer")
        return self.chain


@pytest.fixture
def fake_yahoo(monkeypatch, raw_chain):
    monkeypatch.setattr(FakeTicker, "chain", raw_chain)
    monkeypatch.setattr(FakeTicker, "broken", ())
    monkeypatch.setattr(yahoo.yf, "Ticker", FakeTicker)
    return FakeTicker


def test_config_loads():
    config = load_config()
    assert config["options"]["ticker"] == "^SPX"
    assert config["database"].is_absolute()


def test_choose_expiries_takes_nearest_and_respects_minimum():
    listed = ["2027-01-02", "2027-01-08", "2027-01-29", "2027-02-05"]
    chosen = yahoo.choose_expiries(listed, date(2027, 1, 1), [1, 7, 30], min_days=5)
    assert chosen == ["2027-01-08", "2027-01-29"]
    assert yahoo.choose_expiries(["2027-01-02"], date(2027, 1, 1), [7], min_days=5) == []


def test_parse_symbol():
    assert yahoo.parse_symbol("SPXW270105C07195000") == ("SPXW", date(2027, 1, 5), "C")
    with pytest.raises(ValueError):
        yahoo.parse_symbol("nonsense")


def test_expiry_time_am_pm_and_daylight_saving():
    assert yahoo.expiry_time("SPX", date(2027, 1, 15)) == datetime(2027, 1, 15, 14, 30, tzinfo=UTC)
    assert yahoo.expiry_time("SPXW", date(2027, 1, 15)) == datetime(2027, 1, 15, 21, tzinfo=UTC)
    assert yahoo.expiry_time("SPXW", date(2027, 7, 16)) == datetime(2027, 7, 16, 20, tzinfo=UTC)


def test_expiry_time_for_am_weeklies_and_unknown_roots():
    assert yahoo.expiry_time("SPXO", date(2027, 1, 20)) == datetime(2027, 1, 20, 14, 30, tzinfo=UTC)
    with pytest.raises(ValueError):
        yahoo.expiry_time("XYZ", date(2027, 1, 20))


def test_tidy_chain_keeps_both_roots_on_the_same_date(snapshot):
    assert len(snapshot.options) == 3
    assert set(snapshot.options["root"]) == {"SPX", "SPXW"}
    assert snapshot.options["opt_type"].tolist() == ["C", "C", "P"]


def test_retry_recovers_then_gives_up():
    answers = iter([ConnectionError("first"), "ok"])

    def flaky():
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer

    assert yahoo.retry(flaky, attempts=2, backoff_seconds=0) == "ok"
    with pytest.raises(ZeroDivisionError):
        yahoo.retry(lambda: 1 / 0, attempts=2, backoff_seconds=0)


def test_fetch_snapshot_complete(fake_yahoo):
    result = yahoo.fetch_snapshot(OPTIONS, FAST)
    assert result.status == "complete"
    assert result.spot == 101.5
    assert result.quote_ts == datetime.fromtimestamp(QUOTE_SECONDS, UTC)
    assert result.vix == 17.5


def test_vix_from_another_day_is_not_used(fake_yahoo):
    other_day = datetime.fromtimestamp(QUOTE_SECONDS, UTC) + pd.Timedelta(days=3)
    assert np.isnan(yahoo.fetch_vix(other_day, FAST))


def test_missing_vix_does_not_lose_the_snapshot(fake_yahoo, monkeypatch):
    def fail(self, **options):
        raise ConnectionError("no answer")

    monkeypatch.setattr(fake_yahoo, "history", fail)
    result = yahoo.fetch_snapshot(OPTIONS, FAST)
    assert result.status == "complete"
    assert np.isnan(result.vix)


def test_old_quotes_in_an_open_market_are_stale():
    now = datetime(2027, 1, 5, 14, 44, tzinfo=UTC)
    yesterday, recent = datetime(2027, 1, 4, 21, 20, tzinfo=UTC), now - pd.Timedelta(minutes=15)
    assert yahoo.is_stale(now, yesterday, "REGULAR", 30)
    assert not yahoo.is_stale(now, recent, "REGULAR", 30)
    assert not yahoo.is_stale(now, yesterday, "CLOSED", 30)


def test_fetch_snapshot_flags_a_failed_expiry(fake_yahoo, monkeypatch):
    broken = fake_yahoo("^SPX").options[1]
    monkeypatch.setattr(fake_yahoo, "broken", (broken,))
    result = yahoo.fetch_snapshot(OPTIONS, FAST)
    assert result.status == "partial"
    assert result.failed == [broken]


def test_fetch_snapshot_raises_when_everything_fails(fake_yahoo, monkeypatch):
    monkeypatch.setattr(fake_yahoo, "broken", tuple(fake_yahoo("^SPX").options))
    with pytest.raises(RuntimeError):
        yahoo.fetch_snapshot(OPTIONS, FAST)


def test_unfinished_day_is_left_out():
    during = datetime(2027, 1, 5, 18, tzinfo=UTC)  # 13:00 New York
    after = datetime(2027, 1, 5, 22, 30, tzinfo=UTC)  # 17:30 New York
    assert yahoo.last_finished_day(during) == date(2027, 1, 4)
    assert yahoo.last_finished_day(after) == date(2027, 1, 5)


def test_parse_rates_skips_blanks():
    rates = fred.parse_rates("observation_date,DTB3,DGS1\n2027-01-04,4.1,\n2027-01-05,4.2,4.3\n")
    assert len(rates) == 3
    assert rates["value"].tolist() == [4.1, 4.2, 4.3]


def test_fetch_rates_drops_rows_before_the_start(monkeypatch):
    csv = b"observation_date,DTB3\n1962-01-02,2.7\n2027-01-04,4.1\n"
    monkeypatch.setattr(fred.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(csv))
    assert fred.fetch_rates(["DTB3"], "1990-01-01", FAST)["value"].tolist() == [4.1]


def test_snapshot_round_trip_and_raw_data_is_never_overwritten(tmp_path, snapshot):
    with storage.connect(tmp_path / "t.duckdb") as db:
        assert storage.latest_snapshot(db) is None
        storage.save_snapshot(db, snapshot)
        with pytest.raises(Exception, match="(?i)constraint|duplicate"):
            storage.save_snapshot(db, snapshot)
        info, options = storage.latest_snapshot(db)
        assert info["spot"] == 101.5
        assert info["quote_ts"].timestamp() == snapshot.quote_ts.timestamp()
        assert len(options) == 3


def test_a_database_from_before_vix_was_stored_still_works(tmp_path, snapshot):
    path = tmp_path / "t.duckdb"
    with storage.connect(path) as db:
        storage.save_snapshot(db, snapshot)
        db.execute("ALTER TABLE snapshots DROP COLUMN vix")
    snapshot.ts_utc, snapshot.vix = datetime(2027, 1, 5, 16, tzinfo=UTC), 18.0
    with storage.connect(path) as db:
        assert np.isnan(storage.latest_snapshot(db)[0]["vix"])
        storage.save_snapshot(db, snapshot)
        assert storage.latest_snapshot(db)[0]["vix"] == 18.0


def test_a_download_with_almost_no_bids_does_not_replace_a_good_one(tmp_path, snapshot):
    """After hours Yahoo can return a complete chain in which nearly every bid is zero."""
    with storage.connect(tmp_path / "t.duckdb") as db:
        good = storage.save_snapshot(db, snapshot)
        snapshot.ts_utc = datetime(2027, 1, 5, 2, tzinfo=UTC)
        snapshot.options = snapshot.options.assign(bid=0.0)
        newest = storage.save_snapshot(db, snapshot)
        assert storage.latest_snapshot(db, 0.5)[0]["snapshot_id"] == good
        assert storage.latest_snapshot(db, 0.0)[0]["snapshot_id"] == newest


def test_the_site_says_when_it_shows_an_older_snapshot(tmp_path, snapshot):
    config = load_config() | {"database": tmp_path / "t.duckdb"}
    with storage.connect(config["database"]) as db:
        storage.save_snapshot(db, snapshot)
        assert launch.read_saved(config).problems == []
        snapshot.ts_utc = datetime(2027, 1, 5, 2, tzinfo=UTC)
        snapshot.options = snapshot.options.assign(bid=0.0)
        storage.save_snapshot(db, snapshot)
    saved = launch.read_saved(config)
    assert saved.snapshot["ts_utc"].day == 4
    assert "04 Jan" in saved.problems[0]


def test_newer_partial_snapshot_does_not_hide_a_complete_one(tmp_path, snapshot):
    with storage.connect(tmp_path / "t.duckdb") as db:
        good = storage.save_snapshot(db, snapshot)
        snapshot.ts_utc = datetime(2027, 1, 5, 16, tzinfo=UTC)
        snapshot.failed = ["2027-02-05"]
        storage.save_snapshot(db, snapshot)
        assert storage.latest_snapshot(db)[0]["snapshot_id"] == good


def test_history_updates_instead_of_duplicating(tmp_path):
    rates = pd.DataFrame({"date": [date(2027, 1, 4)], "series": ["DTB3"], "value": [4.1]})
    with storage.connect(tmp_path / "t.duckdb") as db:
        storage.save_history(db, "rates_daily", rates)
        storage.save_history(db, "rates_daily", rates.assign(value=4.2))
        assert storage.latest_yields(db) == {"DTB3": 4.2}
        with pytest.raises(ValueError):
            storage.save_history(db, "snapshots", rates)


def test_launch_falls_back_to_saved_data(tmp_path, snapshot, monkeypatch):
    config = {
        "database": tmp_path / "t.duckdb",
        "options": OPTIONS,
        "download": FAST,
        "history": {"start": "2027-01-01", "tickers": ["^VIX"], "fred_series": ["DTB3"]},
    }

    def fail(*args):
        raise ConnectionError("offline")

    for module, name in [
        (yahoo, "fetch_snapshot"),
        (yahoo, "fetch_daily"),
        (fred, "fetch_rates"),
    ]:
        monkeypatch.setattr(module, name, fail)

    empty = launch.refresh(config)
    assert empty.snapshot is None
    assert len(empty.problems) == 3

    monkeypatch.setattr(yahoo, "fetch_snapshot", lambda *args: snapshot)
    assert launch.refresh(config).snapshot["spot"] == 101.5

    monkeypatch.setattr(yahoo, "fetch_snapshot", fail)
    offline = launch.refresh(config)
    assert offline.snapshot["spot"] == 101.5
    assert len(offline.problems) == 3
    assert offline.history["^VIX"].empty
    assert offline.bill_rate.empty

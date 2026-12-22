"""Tests for the whole surface, on a made-up market."""

import numpy as np
import pandas as pd
import pytest

from vollab.config import load_config
from vollab.pricing import black76_price
from vollab.surface import calendar_report, fit_surface, measures_report, one_per_date
from vollab.svi import SVI

SETTINGS = load_config()["svi"]


def make_points(curve, T, expiry, root="SPXW", count=41):
    k = np.linspace(-0.3, 0.15, count)
    vol = curve.vol(k, T)
    is_call = k >= 0
    prices = {
        side: black76_price(100, 100 * np.exp(k), T, vol + shift, 1, is_call)
        for side, shift in (("bid", -0.001), ("ask", 0.001))
    }
    return pd.DataFrame(
        {
            "expiry": pd.Timestamp(expiry),
            "root": root,
            "T": T,
            "k": k,
            "strike": 100 * np.exp(k),
            "opt_type": np.where(is_call, "C", "P"),
            "iv_bid": vol - 0.001,
            "iv_mid": vol,
            "iv_ask": vol + 0.001,
            **prices,
        }
    )


SHORT = SVI(0.002, 0.05, -0.5, 0.02, 0.1)
LONG = SVI(0.006, 0.05, -0.5, 0.02, 0.1)


def test_a_clean_surface_passes_every_check():
    points = pd.concat(
        [make_points(SHORT, 0.1, "2027-02-01"), make_points(LONG, 0.3, "2027-04-01")]
    )
    slices, skipped = fit_surface(points, SETTINGS)
    assert not skipped
    assert [s.label for s in slices] == ["01 Feb 2027 (SPXW)", "01 Apr 2027 (SPXW)"]
    assert all(s.worst_g_inside > 0 and s.worst_g_anywhere > 0 for s in slices)
    assert all(sum(s.violations.values()) == 0 for s in slices)
    report = calendar_report(slices)
    assert len(report) == 1
    assert report.loc[0, "gap"] > 0


def test_calendar_arbitrage_is_reported_with_its_place_and_size():
    points = pd.concat(
        [make_points(LONG, 0.1, "2027-02-01"), make_points(SHORT, 0.3, "2027-04-01")]
    )
    report = calendar_report(fit_surface(points, SETTINGS)[0])
    assert report.loc[0, "gap"] == pytest.approx(-0.004, abs=1e-4)
    assert report.loc[0, "vol_points"] < 0
    assert -0.3 <= report.loc[0, "k"] <= 0.15


def test_thin_expiries_are_listed_as_skipped():
    slices, skipped = fit_surface(make_points(SHORT, 0.1, "2027-02-01", count=5), SETTINGS)
    assert slices == []
    assert skipped == ["01 Feb 2027 (SPXW)"]


def test_strikes_too_many_standard_deviations_away_are_not_fitted():
    points = make_points(SHORT, 0.1, "2027-02-01")
    points.loc[0, "k"] = -5.0
    slices, _ = fit_surface(points, SETTINGS)
    assert len(slices[0].points) == len(points) - 1


def test_one_smile_per_date_and_a_measures_row_for_each():
    points = pd.concat(
        [
            make_points(SHORT, 0.1, "2027-02-19", root="SPX", count=41),
            make_points(SHORT, 0.1007, "2027-02-19", root="SPXW", count=21),
            make_points(LONG, 0.3, "2027-04-01"),
        ]
    )
    slices, _ = fit_surface(points, SETTINGS)
    assert [s.root for s in one_per_date(slices)] == ["SPX", "SPXW"]
    report = measures_report(slices)
    assert len(report) == 3
    assert report.loc[0, "atm_vol"] == pytest.approx(SHORT.vol(0, 0.1), abs=1e-4)
    assert (report["rr25"] < 0).all()

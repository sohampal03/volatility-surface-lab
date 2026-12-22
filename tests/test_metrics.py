"""Desk measure tests."""

import numpy as np
import pytest
from scipy.stats import norm

from vollab.metrics import (
    constant_maturity_vol,
    delta_strike,
    desk_measures,
    whole_smile_vol,
)
from vollab.pricing import black76_price, forward_delta
from vollab.svi import SVI

T = 0.25
FLAT = SVI(a=0.04 * T, b=0, rho=0, m=0, sigma=0.1)  # 20% vol at every strike
SKEWED = SVI(a=0.002, b=0.08, rho=-0.6, m=0.02, sigma=0.12)
QUOTED = (-0.4, 0.3)


def test_flat_smile_has_no_skew_and_known_strikes():
    measures = desk_measures(FLAT, T, QUOTED)
    assert measures["atm_vol"] == pytest.approx(0.2)
    assert measures["rr25"] == pytest.approx(0, abs=1e-12)
    assert measures["bf25"] == pytest.approx(0, abs=1e-12)
    assert measures["skew_slope"] == pytest.approx(0)
    # With one vol, N(d1) = 0.25 can be solved by hand: k = w/2 - sqrt(w) N^-1(0.25).
    assert measures["k_call"] == pytest.approx(0.005 - 0.1 * norm.ppf(0.25))
    assert measures["k_put"] == pytest.approx(0.005 - 0.1 * norm.ppf(0.75))


@pytest.mark.parametrize("is_call", [True, False])
def test_strike_really_has_a_25_delta(is_call):
    k = delta_strike(SKEWED, 0.25, is_call, QUOTED)
    delta = forward_delta(1, np.exp(k), T, SKEWED.vol(k, T), is_call)
    assert delta == pytest.approx(0.25 if is_call else -0.25, abs=1e-9)
    assert (k > 0) == is_call


def test_equity_like_smile_has_a_negative_risk_reversal():
    measures = desk_measures(SKEWED, T, QUOTED)
    call, put = SKEWED.vol(measures["k_call"], T), SKEWED.vol(measures["k_put"], T)
    assert measures["rr25"] == pytest.approx(call - put)
    assert measures["rr25"] < 0
    assert measures["bf25"] == pytest.approx((call + put) / 2 - measures["atm_vol"])
    slope = (SKEWED.vol(1e-5, T) - SKEWED.vol(-1e-5, T)) / 2e-5
    assert measures["skew_slope"] == pytest.approx(slope, rel=1e-6)


def test_strike_outside_the_quotes_is_not_guessed():
    assert np.isnan(delta_strike(SKEWED, 0.25, True, (-0.4, 0.01)))
    measures = desk_measures(SKEWED, T, (-0.4, 0.01))
    assert np.isnan(measures["rr25"])
    assert measures["atm_vol"] > 0


def test_constant_maturity_interpolates_variance():
    years, vols = np.array([30, 90]) / 365, np.array([0.2, 0.3])
    halfway = constant_maturity_vol(60, years, vols)
    # Variance x days: 30 x 0.04 = 1.2 and 90 x 0.09 = 8.1. The middle is 4.65, over 60 days.
    assert halfway == pytest.approx(np.sqrt(4.65 / 60))
    assert constant_maturity_vol(30, years, vols) == pytest.approx(0.2)
    assert constant_maturity_vol(30, years[::-1], vols[::-1]) == pytest.approx(0.2)


def test_constant_maturity_never_extrapolates():
    years, vols = np.array([30, 90]) / 365, np.array([0.2, 0.3])
    assert np.isnan(constant_maturity_vol(20, years, vols))
    assert np.isnan(constant_maturity_vol(100, years, vols))


def test_whole_smile_vol_equals_the_only_vol_when_the_smile_is_flat():
    strikes = np.linspace(40, 220, 721)
    price = black76_price(100, strikes, T, 0.2, 0.99, strikes >= 100)
    assert whole_smile_vol(strikes, price, 0.99, T) == pytest.approx(0.2, abs=1e-4)


def test_skew_lifts_the_whole_smile_vol_above_at_the_money():
    k = np.linspace(-0.9, 0.4, 2001)
    price = black76_price(100, 100 * np.exp(k), T, SKEWED.vol(k, T), 1, k >= 0)
    assert whole_smile_vol(100 * np.exp(k), price, 1, T) > SKEWED.vol(0, T)

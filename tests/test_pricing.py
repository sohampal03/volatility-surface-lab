"""Pricing tests: published values first, then general laws, then an independent library."""

import numpy as np
import pytest

from vollab.pricing import black76_price, bsm_greeks, bsm_price, forward_delta

# A grid of inputs, so each law is checked for many options at once.
S, K, T, VOL = (
    a.ravel() for a in np.meshgrid([80.0, 100, 120], [90.0, 100, 115], [0.05, 0.5, 2], [0.1, 0.3])
)
R, Q = 0.04, 0.015
BOTH_TYPES = pytest.mark.parametrize("is_call", [True, False])


def test_hull_bsm_example():
    """Hull, chapter 15: S=42, K=40, r=10%, vol=20%, T=0.5."""
    assert bsm_price(42, 40, 0.5, 0.2, 0.1, 0, True) == pytest.approx(4.76, abs=0.005)
    assert bsm_price(42, 40, 0.5, 0.2, 0.1, 0, False) == pytest.approx(0.81, abs=0.005)


def test_hull_greeks_example():
    """Hull, chapter 19: S=49, K=50, r=5%, vol=20%, T=0.3846 (20 weeks)."""
    greeks = bsm_greeks(49, 50, 0.3846, 0.2, 0.05, 0, True)
    assert greeks["delta"] == pytest.approx(0.522, abs=0.001)
    assert greeks["gamma"] == pytest.approx(0.066, abs=0.001)
    assert greeks["vega"] == pytest.approx(12.1, abs=0.05)
    assert greeks["theta"] == pytest.approx(-4.31, abs=0.01)
    assert greeks["rho"] == pytest.approx(8.91, abs=0.01)


def test_put_call_parity():
    forward, df = 101.0, 0.97
    call = black76_price(forward, K, T, VOL, df, True)
    put = black76_price(forward, K, T, VOL, df, False)
    np.testing.assert_allclose(call - put, df * (forward - K), atol=1e-10)


@BOTH_TYPES
def test_greeks_match_finite_differences(is_call):
    def price(s=S, t=T, vol=VOL, r=R):
        return bsm_price(s, K, t, vol, r, Q, is_call)

    greeks = bsm_greeks(S, K, T, VOL, R, Q, is_call)
    h, hs = 1e-5, 1e-2
    expected = {
        "delta": (price(s=S + hs) - price(s=S - hs)) / (2 * hs),
        "gamma": (price(s=S + hs) - 2 * price() + price(s=S - hs)) / hs**2,
        "vega": (price(vol=VOL + h) - price(vol=VOL - h)) / (2 * h),
        "theta": -(price(t=T + h) - price(t=T - h)) / (2 * h),
        "rho": (price(r=R + h) - price(r=R - h)) / (2 * h),
    }
    for name, value in expected.items():
        np.testing.assert_allclose(greeks[name], value, atol=1e-4, err_msg=name)


def test_forward_delta_is_undiscounted():
    call = forward_delta(100, K, T, VOL, True)
    put = forward_delta(100, K, T, VOL, False)
    np.testing.assert_allclose(call - put, 1, atol=1e-12)
    assert ((call > 0) & (call < 1)).all()


@BOTH_TYPES
@pytest.mark.parametrize(("time", "vol"), [(0, 0.2), (1, 0), (1e-12, 0.2), (1, 1e-12)])
def test_no_time_or_no_vol_leaves_only_intrinsic_value(is_call, time, vol):
    strikes = np.array([90.0, 100.0, 110.0])
    intrinsic = np.maximum(100 - strikes if is_call else strikes - 100, 0)
    np.testing.assert_allclose(
        black76_price(100, strikes, time, vol, 0.95, is_call), 0.95 * intrinsic, atol=1e-4
    )


def test_greeks_need_positive_time_and_vol():
    with pytest.raises(ValueError):
        bsm_greeks(100, 100, 0, 0.2, 0, 0, True)


@BOTH_TYPES
def test_against_quantlib(is_call):
    ql = pytest.importorskip("QuantLib")
    kind = ql.Option.Call if is_call else ql.Option.Put
    ours = bsm_price(S, K, T, VOL, R, Q, is_call)
    theirs = [
        ql.blackFormula(kind, k, s * np.exp((R - Q) * t), v * np.sqrt(t), np.exp(-R * t))
        for s, k, t, v in zip(S, K, T, VOL, strict=True)
    ]
    np.testing.assert_allclose(ours, theirs, atol=1e-10)

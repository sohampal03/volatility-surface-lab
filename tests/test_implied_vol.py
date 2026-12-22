"""Implied volatility tests."""

import numpy as np
import pytest

from vollab.implied_vol import implied_vol
from vollab.pricing import black76_price

F, DF = 100.0, 0.97


@pytest.mark.parametrize("is_call", [True, False])
def test_round_trip(is_call):
    """Price with a known vol, then recover that vol from the price."""
    k, t, vol = (
        a.ravel()
        for a in np.meshgrid(
            np.linspace(50, 200, 31), [0.02, 0.25, 1, 3], [0.03, 0.1, 0.2, 0.6, 1.5, 4]
        )
    )
    price = black76_price(F, k, t, vol, DF, is_call)
    intrinsic = DF * np.maximum(F - k if is_call else k - F, 0)
    usable = (price - intrinsic > 1e-6) & (DF * (F if is_call else k) - price > 1e-6)
    assert usable.sum() > 300

    found, reason = implied_vol(price[usable], F, k[usable], t[usable], DF, is_call)
    assert (reason == "ok").all()
    np.testing.assert_allclose(found, vol[usable], atol=1e-6)


def test_mixed_calls_and_puts_in_one_call():
    is_call = np.array([True, False])
    price = black76_price(F, [105, 95], 0.5, 0.25, DF, is_call)
    np.testing.assert_allclose(implied_vol(price, F, [105, 95], 0.5, DF, is_call)[0], 0.25)


@pytest.mark.parametrize(
    ("price", "strike", "time", "is_call", "expected"),
    [
        (9.0, 90, 1, True, "below_intrinsic"),
        (98.0, 90, 1, True, "above_maximum"),
        (88.0, 90, 1, False, "above_maximum"),
        (np.nan, 90, 1, True, "invalid_input"),
        (5.0, 100, 0, True, "invalid_input"),
        (96.5, 100, 0.01, True, "vol_out_of_range"),
    ],
)
def test_impossible_prices_give_nan_and_a_reason(price, strike, time, is_call, expected):
    vol, reason = implied_vol(price, F, strike, time, DF, is_call)
    assert np.isnan(vol)
    assert reason == expected

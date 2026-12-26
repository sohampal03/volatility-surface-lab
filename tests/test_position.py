"""Tests for the user's own option position."""

import numpy as np
import pytest

from vollab.position import MULTIPLIER, Position, next_day_pnl, value_position
from vollab.pricing import bsm_price
from vollab.svi import SVI

CURVE = SVI(a=0.002, b=0.08, rho=-0.6, m=0.02, sigma=0.12)
MARKET = {"curve": CURVE, "T": 0.25, "F": 101.0, "DF": 0.99, "spot": 100.0}
SHORT_CALL = Position("C", 105.0, "19 Mar 2027 (SPX)", -2)


def test_model_price_uses_the_vol_of_the_position_strike():
    value = value_position(SHORT_CALL, **MARKET)
    k = np.log(105 / 101)
    assert value["vol"] == pytest.approx(float(CURVE.vol(k, 0.25)))
    r, q = -np.log(0.99) / 0.25, -np.log(0.99) / 0.25 - np.log(1.01) / 0.25
    assert value["price"] == pytest.approx(bsm_price(100, 105, 0.25, value["vol"], r, q, True))


def test_short_position_has_opposite_greeks_in_dollars():
    short = value_position(SHORT_CALL, **MARKET)
    long = value_position(Position("C", 105.0, SHORT_CALL.expiry, 1), **MARKET)
    assert short["gamma"] < 0 < long["gamma"]
    assert short["theta"] > 0 > long["theta"]
    for name in ("delta", "gamma", "vega", "theta", "value"):
        assert short[name] == pytest.approx(-2 * long[name])
    assert long["value"] == pytest.approx(long["price"] * MULTIPLIER)


def test_nothing_happens_if_nothing_changes():
    pnl = next_day_pnl(SHORT_CALL, np.array([0.0]), 0.0, 0.0, **MARKET)
    assert pnl["unhedged"][0] == pytest.approx(0, abs=1e-9)
    assert pnl["hedged"][0] == pytest.approx(0, abs=1e-9)


def test_hedge_removes_direction_but_leaves_the_gamma_loss():
    moves = np.array([-0.02, 0.0, 0.02])
    pnl = next_day_pnl(SHORT_CALL, moves, 0.0, 1.0, **MARKET)
    assert pnl["unhedged"][0] > 0 > pnl["unhedged"][2]
    assert pnl["hedged"][1] > 0  # a quiet day pays theta
    assert pnl["hedged"][0] < pnl["hedged"][1] > pnl["hedged"][2]


def test_higher_vol_hurts_the_seller():
    calm, stressed = (
        next_day_pnl(SHORT_CALL, np.array([0.0]), change, 0.0, **MARKET)["hedged"][0]
        for change in (0.0, 0.02)
    )
    assert stressed < calm


@pytest.mark.parametrize(
    ("values", "message"),
    [
        (("X", 100, "a", 1), "call or a put"),
        (("C", 0, "a", 1), "Strike"),
        (("C", 100, "a", 0), "Quantity"),
    ],
)
def test_impossible_positions_are_refused(values, message):
    with pytest.raises(ValueError, match=message):
        Position(*values)


def test_short_name():
    assert str(SHORT_CALL) == "-2 x 105 call, 19 Mar 2027 (SPX)"

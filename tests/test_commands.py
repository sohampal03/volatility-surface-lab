"""Tests for the command line."""

import pytest

from vollab.commands import PAGES, parse
from vollab.position import Position

EXPIRIES = ["22 Jan 2027 (SPXW)", "19 Mar 2027 (SPX)", "19 Mar 2027 (SPXW)", "17 Dec 2027 (SPX)"]


@pytest.mark.parametrize("code", PAGES)
def test_every_code_opens_its_page(code):
    assert parse(code, EXPIRIES).page == code
    assert parse(f"  {code.lower()} ", EXPIRIES).page == code


def test_a_leading_slash_is_ignored():
    """The slash key opens the command line, so it is easily typed twice."""
    assert parse("/SURF", EXPIRIES).page == "SURF"
    assert parse("/ pos clear", EXPIRIES).clear_position


def test_menu_entries_with_a_description_work():
    assert parse("SURF  Surface and arbitrage", EXPIRIES).page == "SURF"


@pytest.mark.parametrize(
    ("text", "expiry"),
    [
        ("SMILE MAR27", "19 Mar 2027 (SPX)"),
        ("SMILE 19MAR27 SPXW", "19 Mar 2027 (SPXW)"),
        ("smile dec", "17 Dec 2027 (SPX)"),
        ("SMILE", None),
    ],
)
def test_expiry_can_follow_the_code(text, expiry):
    command = parse(text, EXPIRIES)
    assert command.expiry == expiry
    assert command.error == ""


def test_position_command():
    command = parse("POS -1 7400 C MAR27", EXPIRIES)
    assert command.position == Position("C", 7400.0, "19 Mar 2027 (SPX)", -1)
    assert parse("POS CLEAR", EXPIRIES).clear_position


@pytest.mark.parametrize(
    ("text", "hint"),
    [
        ("BUY", "BUY"),
        ("SMILE FEB27", "FEB27"),
        ("POS", "POS -1"),
        ("POS -1 7400 X MAR27", "POS -1"),
        ("POS 0 7400 C MAR27", "Quantity"),
        ("", "Type"),
    ],
)
def test_mistakes_get_a_helpful_message(text, hint):
    command = parse(text, EXPIRIES)
    assert hint in command.error
    assert command.page is None

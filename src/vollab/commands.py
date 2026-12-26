"""The command line: turn text such as "SMILE MAR27" into an action."""

import re
from dataclasses import dataclass

from vollab.position import Position

PAGES = {
    "DATA": "Option data",
    "OPT": "Pricing and Greeks",
    "SMILE": "Volatility smile",
    "SURF": "Surface and arbitrage",
    "DESK": "Desk measures",
    "VRP": "Risk premium",
    "HEDGE": "Hedging lab",
    "YOU": "Your settings",
}
EXPIRY = re.compile(
    r"^(?P<day>\d{1,2})?(?P<month>JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)(?P<year>\d{2})?$"
)
POSITION_HELP = "Write a position like POS -1 7400 C MAR27, or POS CLEAR to remove it"


@dataclass(frozen=True)
class Command:
    """What to do. If ``error`` is not empty, nothing else is set."""

    page: str | None = None
    expiry: str | None = None
    position: Position | None = None
    clear_position: bool = False
    error: str = ""


def find_expiry(words: list[str], expiries: list[str]) -> str | None:
    """Return the first listed expiry that matches, for example ["19MAR27", "SPXW"]."""
    match = EXPIRY.match(words[0]) if words else None
    if match is None:
        return None
    for label in expiries:
        day, month, year, root = label.upper().replace("(", "").replace(")", "").split()
        if (
            month == match["month"]
            and (match["day"] is None or int(day) == int(match["day"]))
            and (match["year"] is None or year.endswith(match["year"]))
            and (len(words) < 2 or root == words[1])
        ):
            return label
    return None


def _parse_position(words: list[str], expiries: list[str]) -> Command:
    if words == ["CLEAR"]:
        return Command(clear_position=True)
    if len(words) < 4 or words[2] not in ("C", "P"):
        return Command(error=POSITION_HELP)
    expiry = find_expiry(words[3:], expiries)
    if expiry is None:
        return Command(error=f"{' '.join(words[3:])} is not one of the downloaded expiries")
    try:
        return Command(position=Position(words[2], float(words[1]), expiry, int(words[0])))
    except ValueError as error:
        known = str(error).startswith(("Strike", "Quantity"))
        return Command(error=str(error) if known else POSITION_HELP)


def parse(text: str, expiries: list[str]) -> Command:
    """Read one command. Upper and lower case are the same.

    Forms: ``CODE``, ``CODE EXPIRY`` such as SMILE MAR27, ``POS QTY STRIKE C|P EXPIRY`` and
    ``POS CLEAR``. Menu entries with a description after two spaces are accepted too.
    """
    words = text.strip().lstrip("/").strip().split("  ")[0].upper().split()
    if not words:
        return Command(error="Type a code such as SURF")
    code, rest = words[0], words[1:]
    if code == "POS":
        return _parse_position(rest, expiries)
    if code not in PAGES:
        return Command(error=f"{code} is not a code. Try {', '.join(PAGES)} or POS")
    if not rest:
        return Command(page=code)
    expiry = find_expiry(rest, expiries)
    if expiry is None:
        return Command(error=f"{' '.join(rest)} is not one of the downloaded expiries")
    return Command(page=code, expiry=expiry)

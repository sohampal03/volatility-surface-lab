"""Download US Treasury rates from FRED's public CSV file."""

import io
import ssl
import urllib.parse
import urllib.request
from typing import Any

import certifi
import pandas as pd

from vollab.data.yahoo import retry

URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"


def parse_rates(csv_text: str) -> pd.DataFrame:
    """Turn FRED's wide CSV into (date, series, value) rows, in percent. Skips blank days."""
    wide = pd.read_csv(io.StringIO(csv_text), na_values=["."])
    wide["date"] = pd.to_datetime(wide.pop("observation_date")).dt.date
    return wide.melt(id_vars="date", var_name="series", value_name="value").dropna(
        ignore_index=True
    )


def fetch_rates(series: list[str], start: str, download: dict[str, Any]) -> pd.DataFrame:
    """Download the requested series from ``start`` onwards."""
    # Some Python installs on macOS have no root certificates, so use certifi's list.
    secure = ssl.create_default_context(cafile=certifi.where())
    query = urllib.parse.urlencode({"id": ",".join(series), "cosd": start}, safe=",")

    def action() -> str:
        with urllib.request.urlopen(
            f"{URL}?{query}", timeout=download["timeout_seconds"], context=secure
        ) as response:
            return response.read().decode()

    rates = parse_rates(retry(action, download["attempts"], download["backoff_seconds"]))
    return rates[rates["date"] >= pd.Timestamp(start).date()].reset_index(drop=True)

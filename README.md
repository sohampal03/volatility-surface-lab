# vollab: implied volatility surface and delta-hedging lab

Option prices contain a forecast of how much the market expects the S&P 500 to move. This project
extracts that forecast, checks it for errors, and tests what happens when you sell it and hedge.

**Status:** steps 1 to 6 of 7 (data, pricing, implied volatility, surface, desk measures, risk premium) are built. Results and figures will be added as each step is finished.

## Run it

Needs Python 3.11 or newer.

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/streamlit run app/streamlit_app.py
```

Data is downloaded only when the site launches. There is no scheduler. If a download fails, the
site says so and shows the last saved data.

## Test it

```bash
.venv/bin/ruff check . && .venv/bin/pytest
```

## Data and its limits

- **Options:** S&P 500 index options (`^SPX`) from Yahoo Finance, about 10 expiries per launch.
- **History:** daily S&P 500 and VIX from Yahoo, and US Treasury rates from FRED.
- Yahoo quotes can be delayed, and are not perfectly in step with the index price.
- Data is for personal and educational use. Raw data is never committed to this repo.

## Licence

MIT, for the code only.

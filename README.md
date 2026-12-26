# Volatility surface lab

Option prices contain a forecast of how much the market expects the S&P 500 to move. This project
extracts that forecast from real quotes, checks it for errors, and tests what happens when you sell
it and hedge.

I built it to learn how a volatility desk thinks, from a raw quote to an explained profit or loss.
It runs as a dark, keyboard-driven terminal in the browser, called `vollab`. Every screen shows the result, how to read
it and the formula behind it.

![The terminal, showing the volatility surface](docs/figures/terminal.jpg)

## The seven steps

| Code | Question | Method |
|---|---|---|
| `DATA` | What are options trading at? | S&P 500 option chain, downloaded when the site opens |
| `OPT` | What is an option worth? | Black-76, Black-Scholes-Merton, Greeks |
| `SMILE` | What volatility does each price imply? | Forward from put-call parity, then a Newton search |
| `SURF` | Is there one consistent curve? | SVI fit, butterfly and calendar arbitrage checks |
| `DESK` | How would a trader sum it up? | At-the-money vol, 25-delta risk reversal and butterfly |
| `VRP` | Is implied vol usually too high? | VIX against the volatility that followed, since 1990 |
| `HEDGE` | What does selling it earn? | Delta-hedged straddles with profit split by Greek |

## Using the terminal

Press `/` and type a command:

| Type | What it does |
|---|---|
| `SURF` | Opens a screen |
| `SMILE MAR27` | Opens a screen at an expiry |
| `POS -1 7400 C MAR27` | Follows one sold 7,400 call on every screen |
| `POS CLEAR` | Stops following it |

- **Your position** is valued with the fitted smile. Each screen shows its price and Greeks, marks it
  on the charts, and `HEDGE` shows what an index move would do to it, with and without a hedge.
- **Click a dot** on `SMILE` to choose that option instead of typing it.
- **Your notes, name and display** are kept in `data/profile.json` on your computer. Git ignores it.

## Results

Every number here is calculated by `scripts/build_docs.py`. None is typed by hand.

<!-- computed:results -->
Option data from 23 December 2026, downloaded while the US market was open.
History from January 1990 to December 2026.

| Result | Value |
|---|---|
| Quotes used | 2,427 of 5,106 |
| Smiles fitted | 13, typical miss 0.16 to 0.27 vol points |
| Smiles with butterfly arbitrage inside the quotes | 0 |
| Neighbouring expiries failing the calendar check | 3 of 12 |
| 30-day at-the-money vol | 13.2% |
| 25-delta risk reversal, 30 days | -4.7 vol points |
| 30-day vol of the whole smile (VIX method) | 16.6% |
| VIX at the same time | 16.7 |
| Average premium, VIX minus realised vol | +4.0 vol points over 443 months |
| Months when volatility sellers won | 84% |
| Worst month | -53.2 vol points |
| Simulated hedged profit, selling 20% vol when 15% happens | 1.14, formula 1.14 |
| Backtest Sharpe ratio if options are sold at VIX | 2.5 |
| Backtest Sharpe ratio if sold at 0.80 x VIX | 0.0 |
| Break-even option vol | 0.80 x VIX |
| At-the-money vol measured in this snapshot | 0.79 x VIX |
<!-- end -->

### The surface
![Implied volatility surface](docs/figures/surface.png)

### The smile and its fitted curve
![Smile and SVI fit](docs/figures/smile.png)

Low strikes have higher volatility because investors pay for crash protection.

### Volatility is usually overpriced, until it is not
![VIX against realised volatility](docs/figures/premium_history.png)
![Distribution of the monthly premium](docs/figures/premium_histogram.png)

Sellers of volatility win often and a little, and lose rarely and a lot.

### The hedging engine matches the theory
![Simulated profit against the formula](docs/figures/proof.png)

For a delta-hedged short straddle with (positive) option gamma Γ, theory says:

```math
\text{P\&L} \approx \sum \tfrac{1}{2}\,\Gamma S^2\,(\sigma_{\text{implied}}^2 - \sigma_{\text{realised}}^2)\,dt
```

The small gap at low volatility comes from hedging once a day. A test shows it vanishes as the steps
get shorter.

### The backtest profit should not be trusted
![Backtest profit against the assumed option vol](docs/figures/break_even.png)

Free data has no old option prices, so the backtest must assume the volatility at which options were
sold. At VIX itself the result looks excellent. But VIX includes expensive crash puts, so real
at-the-money options are usually cheaper. At a plausible lower level the profit is gone. **The engine
is proven. The profit is not.**

## Run it

Needs Python 3.11 or newer.

```bash
git clone https://github.com/sohampal03/volatility-surface-lab.git
cd volatility-surface-lab
python3 -m venv .venv
.venv/bin/pip install -e ".[dev,report]"
.venv/bin/streamlit run app/streamlit_app.py
```

The site downloads data once, when it opens. There is no scheduler. If a download fails, it says so
and shows the last saved data. For the best quotes, open it between about 16:00 and 22:00 Paris time
on a US trading day.

To refresh the numbers and charts on this page after a launch:

```bash
.venv/bin/python scripts/build_docs.py
```

The same results, with the code beside them, are in [notebooks/report.ipynb](notebooks/report.ipynb).
To run it again:

```bash
.venv/bin/jupyter execute --inplace notebooks/report.ipynb
```

## Tests

```bash
.venv/bin/ruff check . && .venv/bin/pytest
```

<!-- computed:tests -->
153 tests cover the maths, the data handling and the reports.
<!-- end -->

They open every screen of the website, and include Hull's published examples, put-call parity, Greeks against finite differences, prices
against QuantLib, recovery of known SVI curves, a published curve that contains arbitrage, and the
gamma-theta formula on simulated prices.

## Data

- **Options:** S&P 500 index options (`^SPX`) from Yahoo Finance. They are European and
  cash-settled, so put-call parity holds exactly.
- **History:** daily S&P 500 and VIX from Yahoo Finance, US Treasury rates from FRED.
- Yahoo data is for personal and educational use. Raw data is never committed. Only code and derived
  results are.
- Yahoo's own implied volatility is never used as an input, only compared with ours.

## Limitations

- **Quotes:** they can be delayed, and are not perfectly in step with the index price. Taking the
  forward from the options themselves avoids most of this problem.
- **Settlement:** SPX and SPXO options settle on the morning open, SPXW on the close. Time to expiry
  allows for this, but the two families are still slightly different products.
- **One day at a time:** data is collected only when the site opens, so there is no history of the
  surface, and no tracking of real contracts through time.
- **VIX stands in for option prices** in the backtest. This matters a lot, as shown above.
- **The backtest ignores the skew** when the index moves away from the strike, and uses constant
  costs and a constant dividend yield.
- **Few crises:** the results depend on a handful of extreme months.
- **US only:** a European version would need Bloomberg data.

## What I would do with Bloomberg data

1. **Settle the backtest.** Use historical at-the-money implied vol, or real historical option
   prices, instead of a fraction of VIX. This is the most valuable next step.
2. **Add Europe.** Run the same code on Euro Stoxx 50 (SX5E) or CAC 40 options, with €STR as the
   comparison rate.
3. **Track the surface over time**, to see how the risk reversal and term structure move in stress.

An export from the option monitor (OMON) would need one row per option, with these columns:
`underlying, quote_time, spot, expiry, settlement_time, strike, type (C/P), bid, ask, last_trade_time`.
Everything after the data step would stay the same, once the settlement times are added.

## Learn more

- [docs/learning](docs/learning): one short note per step, with the idea, the formula and the
  code that implements it.

Main sources: Hull, *Options, Futures and Other Derivatives*; Gatheral and Jacquier (2014),
*Arbitrage-free SVI volatility surfaces*.

## Licence

MIT, for the code only.

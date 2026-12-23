# Phase 1: getting the option data

## What you just built
A website that downloads S&P 500 option prices when it launches, saves them, and shows them. If a
download fails, it says so and uses the last saved copy.

## The finance idea
An **option chain** lists every call and put for an expiry. Each has a **bid** (the price you can
sell at) and an **ask** (the price you can buy at). We use the middle, the **mid**, as our best
estimate of fair value.

SPX options suit this project for two reasons:
- They are **European**: they can only be exercised at expiry, so put-call parity holds exactly.
- They are **cash-settled**: no shares change hands.

There are three families, and they can share an expiry date:

| Root | Settles | Time used |
|---|---|---|
| SPX (monthly) | On the morning open (AM) | 09:30 New York |
| SPXO (weekly, [new since November 2026](https://www.cboe.com/insights/posts/cboe-introduces-am-settled-weekly-options-on-the-s-p-500-index/)) | On the morning open (AM) | 09:30 New York |
| SPXW (weekly) | On the afternoon close (PM) | 16:00 New York |

AM and PM settlement are 6.5 hours apart, which matters for short expiries, so we never mix them.

## The key formula
Put-call parity:

    C - P = DF x (F - K)

C and P are the call and put prices, K the strike, F the forward price and DF the discount factor.
When K = F the right side is zero, so the call and put cost the same. On the website chart, that is
where the two lines cross.

## How the code does it
| File | Job |
|---|---|
| `config.yaml` | All settings, such as which expiries to download |
| `src/vollab/data/yahoo.py` | Downloads options and index history, and reads option symbols |
| `src/vollab/data/fred.py` | Downloads Treasury rates |
| `src/vollab/data/storage.py` | Saves to and loads from the DuckDB database |
| `src/vollab/data/launch.py` | Runs all of the above once, when the site launches |
| `app/streamlit_app.py` | The website |

**Timing matters.** Yahoo's option quotes arrive about 15 minutes late. In the first minutes after the
US open it still shows the previous day, even though the market is open. The site compares the quote
time with the clock, warns if the quotes are old, and `scripts/build_docs.py` refuses to use them.

Raw snapshots are only ever added, never changed, so any result can be recomputed from them.

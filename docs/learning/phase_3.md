# Phase 3: from raw quotes to a volatility smile

## What you just built
Page 3 of the website. It removes bad quotes, works out the forward price from the options
themselves, and turns every remaining price into an implied volatility.

## The finance idea
**The forward.** To price an option we need the forward price, which depends on interest rates and
dividends. Instead of guessing them, we let the options tell us. Buying a call and selling a put at
the same strike is the same as agreeing to buy the index at that strike. So C - P reveals the
forward the market is using.

**Why dividends drop out.** The market has already put expected dividends into F. Parity gives us F
directly, so we never need a dividend forecast.

**The smile.** If returns were normal with one fixed volatility, all strikes would show the same
implied vol. For equity indices, low strikes show much higher vol. Investors pay up for crash
protection, and markets tend to become more volatile when they fall.

## The key formulas

    C - P = DF x (F - K)

Plotted against K this is a straight line:
- slope = -DF
- intercept = DF x F, so F = intercept / DF
- implied interest rate = -ln(DF) / T

## How the code does it
| File | Job |
|---|---|
| `src/vollab/clean.py` | Removes bad quotes and counts each reason |
| `src/vollab/forward.py` | Fits the parity line and compares the rate with Treasuries |
| `src/vollab/smile.py` | Computes implied vol at the bid, mid and ask |
| `app/views/smile.py` | Page 3 of the website |

Choices worth being able to explain:
- **Only strikes within 5% of the money are used for the forward.** On the first data I looked at,
  a few quotes further away were clearly wrong and spoiled the fit.
- **Pairs with tight spreads count for more**, because their mid price is more reliable.
- **Warnings are shown, not hidden.** An expiry is flagged if pairs break parity by more than their
  spread, or if its implied rate is far from Treasuries even after allowing for noise.
- **Results are not stored.** They are recomputed from the raw data in a fraction of a second, so
  they can never be out of date.

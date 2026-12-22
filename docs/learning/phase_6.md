# Phase 6: the variance risk premium

## What you just built
Page 6 of the website. It compares VIX with the volatility that followed, for every month since 1990.

## The finance idea
VIX is the price of volatility for the next 30 days. Realised volatility is what then happened. If
VIX were a pure forecast, it would be too high about as often as too low. It is not: it is usually
too high.

The difference is the **variance risk premium**. Think of insurance. A home insurer collects more than
it expects to pay out, because it carries the risk of a disaster. Option sellers do the same for
market crashes. Buyers accept the cost because options pay off when everything else is falling.

The premium is not free money. The seller wins often and a little, then loses rarely and a lot, and
the losses come at the worst possible time.

## The key formulas

    Realised vol = sqrt(252 / 21 x sum of the next 21 squared daily log returns)
    Premium in vol points = VIX - realised vol
    Premium in variance   = VIX^2 - realised vol^2

VIX covers 30 calendar days, which is about 21 trading days.

## How the code does it
| File | Job |
|---|---|
| `src/vollab/realized.py` | Realised vol of the days that follow each date |
| `src/vollab/vrp.py` | The premium, separate windows and statistics |
| `app/views/premium.py` | Page 6 of the website |

- **No peeking.** VIX is read at the close, and only the days after it count. A test checks that a
  crash affects the day before it, but not the day itself.
- **Separate windows.** Headline numbers use windows that share no days. Overlapping windows are
  nearly copies of each other and would make the result look far more certain than it is.
- **The average return is not subtracted.** Over one month it is tiny and hard to measure, and
  variance swaps are settled without it.

## Limits
- VIX uses the whole smile, so it is usually above at-the-money vol. The premium on at-the-money
  options is therefore smaller than the one shown here.
- There are no trading costs, and VIX itself cannot be traded.
- The statistics depend on a few crises. A sample with one more or one fewer would look different.

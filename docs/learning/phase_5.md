# Phase 5: the numbers a trader quotes

## What you just built
Page 5 of the website. It shrinks each smile to three numbers, shows how vol changes with maturity,
and explains the gap between our 30-day vol and VIX.

## The finance idea

| Measure | Formula | What it tells you |
|---|---|---|
| At-the-money vol | vol at K = F | The level |
| 25-delta risk reversal | vol(25-delta call) - vol(25-delta put) | The tilt |
| 25-delta butterfly | average of those two - at-the-money vol | The curvature |
| Skew slope | d(vol)/dk at k = 0 | How steep the smile is at the money |

**Why delta and not a fixed strike?** A strike 5% away is a big move for a one-week option and a small
one for a one-year option. Delta adjusts for time and vol, so the two can be compared.

**Why is the risk reversal negative for equity indices?** Many investors own shares and want puts as
insurance. Few people naturally sell that insurance. Vol also tends to jump when markets fall. Both
push up the price of low strikes.

## The key formulas

    Call delta = N(d1),  put delta = N(d1) - 1,  d1 = -k / sqrt(w) + sqrt(w) / 2
    Fixed maturity: interpolate w = vol^2 T in a straight line, then vol = sqrt(w / T)
    Whole smile:  vol^2 = 2 / (DF T) x integral of (out-of-the-money price / K^2) dK

## How the code does it
| File | Job |
|---|---|
| `src/vollab/metrics.py` | All the measures |
| `src/vollab/surface.py` | Applies them to every expiry |
| `app/views/measures.py` | Page 5 of the website |

- **The 25-delta strike must be searched for.** Delta depends on vol, and vol depends on the strike.
- **Nothing is guessed.** If a 25-delta strike or a 30-day point is not covered by quotes, the page
  says "Not quoted".
- **Delta convention:** undiscounted forward delta. Always say which one you use, because spot delta
  gives a slightly different strike.

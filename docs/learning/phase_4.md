# Phase 4: one smooth surface, checked for arbitrage

## What you just built
Page 4 of the website. It fits a smooth curve through each smile, tests whether the curves would
allow free money, and joins them into a 3D surface.

## The finance idea
**Why a curve?** The market quotes only some strikes. To price anything in between, or to measure
the slope of the smile, you need a smooth function.

**Butterfly arbitrage (one expiry).** Buy two outer strikes and sell the middle one twice. The payoff
is never negative, so it must cost something. If the curve makes it cost less than zero, that is
free money. It is the same as saying some outcome has a negative probability.

**Calendar arbitrage (across expiries).** Uncertainty can only build up with time. So total variance
w = vol^2 x T must not fall as maturity rises, at the same k. Vol itself may fall. Total variance
may not.

## The key formulas

    SVI:       w(k) = a + b [rho (k - m) + sqrt((k - m)^2 + sigma^2)],   k = ln(K/F)
    Butterfly: g(k) = (1 - k w'/(2w))^2 - (w'^2/4)(1/w + 1/4) + w''/2  must be >= 0
    Calendar:  w(k, later) >= w(k, earlier)

| Parameter | What it does |
|---|---|
| a | Moves the whole curve up or down |
| b | Steepness of both wings |
| rho | Tilts the curve |
| m | Moves it left or right |
| sigma | How rounded the bottom is |

## How the code does it
| File | Job |
|---|---|
| `src/vollab/svi.py` | The SVI curve, its fit and g(k) |
| `src/vollab/arbitrage.py` | Density, calendar check and raw-quote checks |
| `src/vollab/surface.py` | Fits every expiry and builds the reports |
| `app/views/surface.py` | Page 4 of the website |

- **Weights:** each quote counts as 1 / its bid-ask width in vol, so precise quotes matter more.
- **Several starting points:** the search can get stuck, so it starts from eight places and keeps
  the best.
- **Problems are shown, not hidden.** The switch on the page turns on an optional repair, which
  punishes negative probabilities during the fit.

## What went wrong, and what it taught me
The first version passed every test on made-up data, then gave absurd curves on real quotes. SPX
options are quoted far below the forward but only a little above it. So nothing controlled the
right-hand side, and the curve exploded there while still fitting the quotes well.

Two changes fixed it: the lowest point of the curve (roughly m) must stay inside the quoted strikes,
and strikes more than six standard deviations away are ignored. **A small fitting error does not
prove that a curve is sensible.**

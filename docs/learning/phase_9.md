# Phase 9: the terminal, and a position of your own

## What you just built
A dark terminal with a command line. You can follow one option of your own on every screen, and ask
what would happen to it if the index or volatility moved.

## The idea
A trader does not look at Greeks for their own sake. They ask: **what do I lose if I am wrong?** The
"My position" tab on `HEDGE` answers that by pricing the option again at a new index level, a new vol
and a later date.

It draws two lines:
- **No hedge.** A sold call loses when the index rises.
- **Delta hedged.** The straight-line part of the risk is gone. What remains is curved: a sold option
  makes a little if nothing happens, and loses in **both** directions after a big move. That curve is
  negative gamma.

## The formulas

    Value of the position = price x quantity x 100 dollars
    P&L without a hedge   = (new price - old price) x quantity x 100
    P&L with a hedge      = P&L without a hedge - delta x (new index - old index)

The vol comes from the fitted smile at the strike of your option, not from at-the-money vol. The
interest rate and dividend yield are the ones that agree with the forward found on `SMILE`.

## How the code does it
| File | Job |
|---|---|
| `src/vollab/position.py` | Values the position and reprices it after a move |
| `src/vollab/commands.py` | Understands commands such as `SMILE MAR27` |
| `src/vollab/data/profile.py` | Saves your settings on your own computer |
| `app/theme.py`, `app/terminal.css` | The look of the terminal |

## What went wrong, and what it taught me
A download made late in the evening said it was complete, but only 6% of its quotes had a live bid.
Several screens could not work with it. Now the site checks how many quotes are usable, keeps the last
good download, and says so. **"The download worked" and "the data is usable" are two different
checks.**

## Limits
- The hedge is set once and not changed. Real hedges are adjusted as the index moves.
- The vol of your option stays the same when the index moves, unless you change it with the slider. In
  reality, index vol usually rises when the index falls.
- This is a what-if on a model. It is not a prediction or investment advice.

# Phase 7: selling volatility and hedging it

This is the core of the project. Read it slowly, with page 7 of the website open.

## What you just built
An engine that sells a one-month straddle, hedges its delta, and explains every point of profit or
loss. It is proven on simulated prices first, then run on the S&P 500 since 1990.

## The finance idea

**The trade.** Sell one call and one put at the same strike. You receive the premium. If the index
stays still, you keep most of it. If it moves far in either direction, you lose.

**The hedge.** When the index rises, a short straddle's delta becomes negative, so you buy index.
When it falls, delta becomes positive, so you sell. You always buy after a rise and sell after a
fall. That loses a little each time, and this loss is **gamma**.

**Why do it, then?** Because each day that passes makes the options you sold worth less. That gain is
**theta**. The trade is a race: theta comes in steadily, gamma goes out with every move.

**Who wins the race?** If the index moves exactly as much as the implied vol says, the two cancel.

## The key formula, step by step
For a hedged short straddle, with G the (positive) gamma of the straddle:

1. A move dS costs 1/2 x G x dS^2.
2. On average dS^2 = S^2 x realised^2 x dt. So gamma costs about 1/2 G S^2 realised^2 dt.
3. The Black-Scholes equation says theta plus interest pays exactly 1/2 G S^2 implied^2 dt.
4. Subtract:

       P&L = sum of 1/2 G S^2 (implied^2 - realised^2) dt

**Watch the sign.** G is the gamma of the straddle, which is positive. The seller's own gamma is -G.
If you put the seller's negative gamma in, you need a minus sign in front.

## Why vega matters if you hold to expiry
At expiry only the actual moves count, so implied vol changes along the way do not change what the
options finally pay. But a trading book is **valued every day**. If implied vol jumps, the options
you are short are suddenly worth more, and you show a loss now. That can trigger margin calls or a
risk limit, and force you to close at the worst moment. March 2020 on page 7 shows this: vega was a
large part of the loss in the first days.

## What the results say

**On simulated prices** the average profit matches the formula, it is about zero when implied equals
realised, and hedging four times as often roughly halves the spread of results.

**On history** the result depends almost entirely on one assumption. Free data has no old option
prices, so the vol we sold at must be guessed as a fraction of VIX.

- At 1.00 x VIX the Sharpe ratio looks spectacular. That is a warning sign, not a success.
- The break-even fraction is shown on the page. At this phase's first run it was about 0.80.
- On the same day, real at-the-money vol was just under 0.80 x VIX. One day proves nothing about
  the average since 1990, but it shows that the assumption is not a detail.

The honest conclusion: **the engine is proven, the historical profit is not.** Much of the premium in
VIX belongs to the crash puts, which this trade does not sell.

## How the code does it
| File | Job |
|---|---|
| `src/vollab/hedging.py` | Simulates prices, sells the straddle, hedges, keeps the account |
| `src/vollab/attribution.py` | Splits P&L into Greeks, and computes the formula |
| `src/vollab/backtest.py` | Runs it since 1990, statistics and break-even |
| `app/views/hedging.py` | Page 7 of the website |

- **Two independent calculations.** Daily P&L comes from the cash account, not from the Greeks. The
  Greeks then explain it, and whatever they miss is shown as "Not explained".
- **The trading-day clock.** One day is 1/252 of a year, so weekends cost no theta. On a calendar
  clock, Friday to Monday would show three days of theta against one day of moves. Theta would look
  too generous on Mondays and too small on other days.
- **The strike is set at the forward**, so the straddle starts almost delta-neutral.

## Limits
- Implied vol is VIX times a constant. The real ratio changes over time.
- One vol is used for every strike, so the effect of the skew when the index falls is missing.
- Costs are constant. In a crisis they would be much higher.
- VIX looks 30 days ahead, so it is a poor guide to vol in the option's last days.

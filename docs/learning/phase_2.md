# Phase 2: pricing, Greeks and implied volatility

## What you just built
A calculator that prices options, measures what moves the price, and runs backwards from a market
price to the volatility inside it. Try it on page 2 of the website.

## The finance idea
An option's price depends on the index level, strike, time, interest rate, dividends and volatility.
Everything except **volatility** can be observed. So quoting a price and quoting a volatility are
two ways of saying the same thing. Traders prefer volatility because it can be compared across
strikes and expiries.

**Black-76** prices from the forward, and **Black-Scholes-Merton (BSM)** from the spot. They are the
same model: put F = S e^((r-q)T) into Black-76 and you get BSM. We use Black-76 for market data
because the forward already includes rates and dividends, so we never have to guess dividends.

## The key formulas

    call = DF [F N(d1) - K N(d2)]        put = DF [K N(-d2) - F N(-d1)]
    d1 = [ln(F/K) + sigma^2 T / 2] / (sigma sqrt(T))        d2 = d1 - sigma sqrt(T)

N(d2) is the model's risk-neutral probability that the call finishes in the money.

| Greek | Question | For the option owner |
|---|---|---|
| Delta | How much do I gain if the index rises 1 point? | Call +, put - |
| Gamma | How fast does my delta change? | + |
| Vega | How much do I gain if volatility rises? | + |
| Theta | How much do I lose as time passes? | Usually - |
| Rho | How much do I gain if rates rise? | Call +, put - |

## How the code does it
| File | Job |
|---|---|
| `src/vollab/pricing.py` | Black-76, BSM and the Greeks |
| `src/vollab/implied_vol.py` | The backwards search |
| `app/views/pricing.py` | Page 2 of the website |

The search uses **Newton-Raphson**: next vol = vol - (model price - market price) / vega. It is
fast, but can jump too far where vega is tiny. So the code always keeps a low and a high vol around
the answer, and goes to the midpoint whenever Newton tries to leave. If no volatility fits, it
returns no number and says why.

**How we know it is right:** the tests match Hull's published examples, put-call parity, slopes
measured by nudging each input, and the independent QuantLib library.

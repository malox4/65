# Pullback65: independent reproduction of a public strategy idea
Source reel https://www.instagram.com/reel/DhHSRKbOYKw/ (@pj.wins).
Visible sequence: Vembit -> AI Desk/Plugins -> copy MCP link -> connect Claude
-> describe a one-minute pullback in a trend during sufficient volatility,
with stop and target -> copy generated rules -> enable bot. Exact generated
parameters were not legible/available. No verified order history in the reel.
This is NOT the proprietary Vembit code, nor a reproduction of exact strategy.
Vendor docs: https://vembit.com/ai-desk, https://vembit.com/connect-your-ai,
https://vembit.com/answers/vembit-fees-and-spreads,
https://vembit.com/answers/is-vembit-regulated.

## Frozen proxy
EMA20/50 direction + EMA20 slope, recross EMA9 after a pullback,
ATR14/close >=0.08%, 1.2 ATR fixed risk, 2R target, symmetric long/short.
Three variants: fixed; move initial stop to entry after closed +1R;
fixed with slower trend confirmation from closed 3x bars. No forced time exit.
All are research only. No order APIs, no Vembit login, no money deposited.
Signal after completed bar, hypothetical entry at next completed close,
SL checked before TP for ambiguous bar, no modeled gap slippage (no open
in 5m quotes). Whole final bar MFE/MAE can include post-exit extremes.
All results are unlevered initial notional % with total cost modeled as
0.04%, 0.16%, 0.25%; no funding/liquidation/portfolio risk modeled.
Open positions tracked as marks, excluded from realized stats.
Cost sensitivity repeats the same paths; do not count them as new trades.

5m: public quote source stock_quote_source, 20 crypto symbols, 256 completed
5m bars per symbol from 2026-12-18 23:00 UTC to 2026-12-19 20:20 UTC boundary.
19 symbols traded. Only ~21 hours, not a validated edge, not 1-minute data.
The raw data are not republished; supply timestamp/high/low/close JSON arrays,
one file per ticker, for reproducibility. H1: local prior futures archive,
91 symbols traded, Aug 1 to Dec 15 2026; a distinct timeframe adaptation.
No selection or parameter optimization from these results.

`python -m orbit.pullback65 --quotes /tmp/vembit65 --archive perp`
`PYTHONPATH=.:orbit python -m unittest discover -s orbit -p 'test_*65.py'`
Results in pullback65_results.csv. All variants negative at both 0.04% and
0.16% modeled costs. No strategy approved for live trading. Tests use
real historical prices/counterfactual fills, not independent AI requests.

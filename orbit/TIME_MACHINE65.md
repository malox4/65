# Orbit 65 Time Machine (research)
Inspired by the 11-module [Day Trader skill](https://github.com/Jakeschincariol/day-trader-skill) (MIT). The original is stock-first; its simulator samples historical OHLC ratios by time of day. This implementation works on local, already acquired crypto hourly archives. It performs no live requests, order placement or Telegram delivery.

## Pipeline
Scanner -> news and event review -> entry confirmation -> exit plan -> Time Machine -> size/risk review -> paper journal -> notifications. Only Time Machine and the existing research pipeline are implemented here. News/risk integration still requires validation.

## API
In the feature/orbit-research branch, after installing pandas and numpy in the existing service environment, put the historical data under perp/ (monthly USDT-M 1h ZIP files and optional recent JSON snapshots as used by short24_far.py).
Start the existing application as documented in README.md. Request:

    GET /api/time-machine?coin=WLFI&time=2026-12-14T12:00:00Z&entry=0.00684&stop=0.0070428214&target=0.0063329465

Calculates 10,000 seeded 12-hour paths from only the preceding 60 days; at least 480 valid hourly candles. Samples three-hour contiguous blocks from a +/-2-hour UTC window. Same-bar TP and SL count as SL. Stop gaps use the worse of stop and bar open. Fees/slippage assumption: 0.16% round trip, no funding/liquidation. This produces conditional scenario frequencies, not calibrated probabilities. The API refuses stale/missing last hourly bar.

## Reproduce research
    python orbit/test_time_machine65.py
    python orbit/time_machine65.py --bars perp --plans orbit/short24_far.csv
Recorded CSV includes actual historical trade outcome only for retrospective evaluation, never an input to its own simulation. Prior records must have exited before the plan timestamp. Research gate requires positive simulated return and at least 20 prior completed trades with positive average; illustrative only, not deployment approval.

158 plans, 142 simulated (1.42 million paths), 16 insufficient history. 23 passes, mean +0.442% actual net, 11 profitable; 119 waiting, mean +0.140%, 52 profitable. Selection uses already studied data; the later-period waiting cohort outperformed the pass cohort. No claim of a validated edge. The user needs forward paper validation, independent data and operational delivery before relying on this filter.

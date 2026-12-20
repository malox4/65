# Stop removal / stop-recovery research (paper only)

Universe frozen using Aug–Oct 2026 minute history: rank weighted percentile of 99th-percentile 5m range (35%), 95th-percentile 1h range (30%), share of 1h ranges >=3% (25%) and share of 5m ranges >=1.5% (10%). Require median daily quote volume >=15m USDT; force 1000PEPE as requested. No forward data used. Calendar coverage >=98%.

One best exploratory profile per coin and direction from 50 adapted channels x six timeframes x regime x mix x exit grid. Grid fit only (Aug–Sep, >=20 outcomes); rank profiles on min of fit and Oct validation score (>=10 outcomes). Original stricter approval gate preserved in validated column: only 1 of 40 passes; other 39 are explicitly exploratory, not live signals. No November result enters selection. 1000PEPE added to prior matrix using own real 1m aggregate; 1e-7 assumed tick. Archived minute prices used for next-open and TP/SL ordering, not actual fills.

November entry cohort; track through Dec 18 inclusive. Paired study one exposure per coin until ordinary SL/TP exit, then independently observe what would have happened without stop. Same-minute SL and TP counts SL first and cannot count later recovery. The 4.5% adverse threshold is only a stress diagnostic, not actual cross liquidation. No time exit. No target by end is censored.

Separate chronological $300 paper portfolios, 20x hint, $400 notional, $20 min margin, max three simultaneous positions, 2% initial hypothetical stop risk and 3% aggregate admission filter in both variants. Without stop those are NOT actual loss caps. 0.22% modeled round-trip expense (half each side). Actual minute OHLC, conservative simultaneous worst extremes for cross stress, maintenance proxy 0.5% of adverse nominal; liquidate simulated positions if stressed equity <= maintenance and halt. Not Binance engine: no live mark prices, funding, maintenance tiers, liquidation fees, collateral transfers or tick sequence. Report final mark-to-market equity and stress drawdown. No real orders.

Reclaim experiment uses same test cohort retrospectively: old SL touch before TP, wait for a complete 5m candle to reclaim, enter next open with new stop beyond observed extreme, original TP, 24h pending-entry expiry, no forced exit. Exploratory only, needs new holdout; did not improve results.

Run in repo workspace with minute and prior pilot archives:
```sh
python -m orbit.multitf_download --coins 1000PEPE --months 2026-08 2026-09 2026-10 2026-11
python -m orbit.stopshadow65
python -m orbit.stopshadow_download
python -c 'from orbit.stopshadow65 import gen_candidates;gen_candidates()'
python -c 'from orbit.stopshadow65 import report,reclaim_report;report();reclaim_report()'
python -m unittest orbit.test_stopshadow65 -v
```

# Time Machine: forward scenarios and exit comparisons

The existing read-only `/api/time-machine?coin=...&time=...&entry=...&stop=...&target=...`
now includes a `scenarios` object. It is an offline research module, not an order executor.
The simulated horizon is 12 hours, built from 10,000 resampled historical OHLC paths,
using only previously closed hourly candles from the preceding 60 days and matching
UTC time within two hours. All exit plans share the same paths.

- `price_fan`: conditional historical 5/25/50/75/95 percentiles for the future close, each hour.
- `exit_plans`: average net return on notional, positive fraction, net return percentiles,
  worst/best sampled outcomes, mean of worst 5% (CVaR), reasons, duration and double-cost sensitivity.
- `representative_paths`: actual simulated paths ranked by realized P&L (min, p05, median, p95, max),
  final exit, duration, MFE/MAE bounds, and partial exit flag. Close path on final candle can be after exit.
- `stress`: explicit adverse opening gap of 2 initial risk units, doubled modeled fees; not assigned a probability.

Rules: original fixed SL/TP; six-hour time cutoff; move SL to entry on subsequent
bar if previous close achieved +1R; trail one risk unit behind a close at +1R or
higher, never loosen SL; take half at +1R, retain original target for the rest and
move remaining SL to entry from the next bar. Entry-price stop is not net breakeven
because costs are charged. If initial target <=1R, the half rule is omitted.

Initial risk R is the absolute initial SL distance. All costs are 0.16% of initial
notional for entry and total exit. Intrabar order unknown: stop has priority,
opening gap against a stop gets the worse opening price. Limit fills assumed;
no funding, order book, liquidation model, news conditioning or portfolio margin.
Percentiles and observed extremes are not guaranteed future limits. Stress can
be exceeded. No live history refresh or scheduled alerts are added.

## Validation

`PYTHONPATH=.:orbit python -m unittest discover -s orbit -p 'test_*65.py'`

`python -m orbit.scenario65` generates `orbit/scenario65_results.csv` from
the existing frozen short24_far plans and archived futures candles. The fixed
12-hour window evaluates all five rules for 142 eligible plans (710 outcomes).
No per-trade rule optimization is used; the group called check contains 30 trades
and all five exit rules show negative average realized returns on that group.
This does not establish a robust edge or validate predictive probability calibration.

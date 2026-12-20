# Multi-timeframe research (paper only)

All 50 repository-adapted channels are evaluated independently by symbol, entry timeframe, side, 48-hour BTC market regime and exit grid. They are **not** exact Pine executions. No orders or live bots are enabled.

* 1/5/15/30 minute candles originate from public USD-M 1m OHLCV archives (each aggregate requires all expected candles). 60/240 minute use the existing hourly archive; 240 uses complete 4-hour groups. Earlier hourly bars supply higher-frame indicator warmup.
* Solo: original channel on the native timeframe. Mix: channel plus EMA20/50 directional agreement from next higher timeframe; an additional mix agrees with both next higher and 4h (where distinct). Only bars closed by entry are used. No future bar projection.
* 9 SL/TP configurations: 0.8/1.2/1.8 ATR, floor 0.4%, target 2/2.5/3 gross R; 0.22% modeled round-trip expense incl stress. Risk filter on 300 USD, 20x, 20 USD min margin and 2% per-trade risk, 3% aggregate, <=3 open positions. Fixed 400 USD nominal. Entry at next open; simultaneous TP/SL resolves stop first, adverse opening gaps filled at open; no forced expiry. Trades crossing a partition do not contribute outcomes for that partition.
* Fit-best config selected only on training data (min 30 closed trades and positive shrinkage score); validation separately requires >=10 closed, positive mean R and score > -0.10. Test never ranks or approves. Rejections remain in profile book. No historical funding, maintenance margin/liquidation, or intrabar tick fill modeling; drawdown is based on closed balances.
* Pilot: Aug–Sep fit, Oct validation, Nov test (2026). Annual 60/240: Jan–Aug fit, Sep–Nov validation, Dec 1–19 04:00 UTC test. Annual 1–240: Jan–Aug fit, Sep–Oct validation, Nov test (archive through Nov). Previously studied dates are not pristine OOS. November data from actual minute history rather than reconstructed H1.
* Multiple comparisons across profiles inflate false-positive risk. No live-trading permission is granted.

Reproduce pilot:
```sh
python -m orbit.multitf_download --months 2026-08 2026-09 2026-10 2026-11
python -m orbit.multitf65 --workers 7 --out orbit/multitf_pilot
python -m orbit.multitf_profiles --roots orbit/multitf_pilot --out orbit/multitf_pilot_profiles.csv.gz
```

Reproduce Jan–Nov multi-timeframe:
```sh
python -m orbit.multitf_download
python -m orbit.multitf65 --months 2025-12 2026-01 2026-02 2026-03 2026-04 2026-05 2026-06 2026-07 2026-08 2026-09 2026-10 2026-11 --period 2026-01-01 2026-09-01 2026-11-01 2026-12-01 --workers 7 --out orbit/multitf_annual
```
Archive gaps or insufficient history are not imputed. The short pilot includes newly listed assets; they may lack the full annual history.

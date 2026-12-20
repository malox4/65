# Fleet65: one-slot paper selector

Judge remains the plan producer per symbol. This separate replay ranks approved
plans that share a UTC decision timestamp and reserves exactly one paper slot
before simulated fill. Rejecting a candidate does not prevent its independent
shadow outcome from being logged. Only selected filled and settled trades add
to the wallet; candidates seen while busy cannot reopen stale signals.

## Run

Use the same original Fleet65 source bundle or regenerate one from complete
archive days (UTC end exclusive). Keep the candles and source report private.

    python -m orbit.fleet65 --archive /path/to/archive --start 2026-12-01 --end 2027-01-01 --out /path/to/fleet
    python -m orbit.selector65 --source /path/to/fleet --start 2026-12-01T00:00:00Z --end 2027-01-01T00:00:00Z --out /path/to/comparison
    python -m unittest orbit.test_selector65 orbit.test_fleet65

Selector inputs are summary.json, trades.csv and decompressed audit.jsonl.
The original Fleet65 analysis uses 20 markets, four-hour decision windows, and
one hypothetical filled trade per symbol and day; it does not produce a
continuous multi-market feed. Do not infer zero missed signals from this replay.

## What is compared

18 rules on the same approved plans: stable first and pseudo-random baselines,
Fleet quality, cross-timeframe agreement, historical win and full-target rates,
fill sample count, settled symbol sample count and shrunk realized return,
nearest and furthest gross target move, net reward/risk, fill rate, shortest
historical duration, validation return in R, robust and downside-adjusted R,
and a prior positive-symbol rule that can abstain. Historical path statistics
are scenario features, not probabilities calibrated on actual signals.
No-fill and outcome are not visible to ranking; causal symbol statistics use
shadow outcomes only once their recorded resolution is at or before the next
decision. All 18 rules use the same cost assumptions, 300 USDT initial wallet,
0.5% planned maximum loss per ticket including modeled cost and no leverage.
Gap losses can be worse. Returns do not model funding, observed depth or
liquidation. Drawdown is on closed wallet, not intratrade equity.

Output: summary.csv and summary.json, selected.csv with closed paper positions,
and shadow.jsonl with frozen plans, rank scores and outcomes for every candidate.
Win rate uses only selected filled, closed, net profitable trades in its
numerator and all selected filled/closed trades in its denominator. An expired
entry is reported separately. PnL from the shadow journal never credits the wallet.

December is exploratory, not independent validation. Freeze the rule, source
and cost assumptions before using another period to compare against baselines.
No broker, alert, or live order is connected.

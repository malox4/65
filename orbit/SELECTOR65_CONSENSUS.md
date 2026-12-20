# Fleet65: consensus, zones, exit and context experiments (paper only)

Fork of the one-slot experiment. Nothing here connects accounts, orders or
notifications. Use the same archived one-minute candles and approved candidate
journal. The experiment is exploratory because December has been inspected.

## Inputs and one-change-at-a-time comparisons

- Strict direction: exactly 50 existing **Python proxy** strategies, one vote
  per strategy across 1/5/15/60/240m closed data. A strategy with both signs
  abstains. Need 35 of all 50, not 70% of only active strategies. The independent
  strict arm scans all markets every four hours. Separate diagnostic arm using
  70% of at least 20 active votes is not a relaxed fallback in strict mode.
- Price zones: group coherent original tuples with the same entry type and
  distinct supporting timeframes, with frozen full cluster widths of 0.25% in
  entry and 0.40% in target relative to the last known close. Keep a complete
  existing plan, optionally with structural stop beyond prior closed swing, not
  arbitrary recombination. Timeframe support is not literal independent
  TradingView or LLM votes. No claim to recreate closed Pine scripts or infer a
  verified order-block/FVG price from an indicator label alone.
- Fixed-plan exits: matched initial SL/final TP, not mixed with the adaptive
  partial-exit library. Compare original time limit, hard SL/TP without the
  time limit, causal 30-minute stagnation and stagnation with fee break-even
  after a +1R close. Possible FX/crypto futures carry, funding, liquidation and
  depth omitted. Reservations remain while open even overnight; open at cutoff
  is not a realized fill or credited win. A gap can cause a loss despite a
  protective stop.
- Separate context layers: 24h closed quote volume (liquidity proxy, not a
  depth/quote), last 4h closed BTC return and BTC correlation on trailing 5m
  returns, scheduled macro window plus timestamped external evidence when
  supplied. Source clocks UTC; no assumed future reaction to Fed news.
  News/mentions, unlocks, whale, sniper, pump/dump, buyback and map observations
  without authorized dated data abstain. No guessed analyst positions.

## Commands

    python -m unittest orbit.test_selector65 orbit.test_fleet65 orbit.test_selector65_exit orbit.test_selector65_experiment
    python -m orbit.selector65_experiment --archive ARCHIVE --source FLEET --out OUT --start 2026-12-01T00:00:00Z --end 2026-12-20T00:00:00Z --events orbit/selector65_fed_events.json
    python -m orbit.selector65_exit_replay --archive ARCHIVE --source FLEET --out OUT --start 2026-12-01T00:00:00Z --end 2026-12-20T00:00:00Z
    python -m orbit.selector65_context --source FLEET --signals OUT/signals.jsonl --macro orbit/selector65_fed_events.json --out OUT --start 2026-12-01T00:00:00Z --end 2026-12-20T00:00:00Z

For private external data add `--external /path/to/events.jsonl` to the last
command. Normalize before use; one JSON object per line. Example synthetic
schema: `{"kind":"whale_flow","symbol":"BTC","event_utc":"2026-12-19T12:00:00Z","known_by_utc":"2026-12-19T12:03:00Z","source_id":"private-record-id","evidence_group":"underlying-data-source","side":-1}`.
Market-side tags must be deliberately classified upstream, not guessed from an
unlabeled transfer. A map record uses `kind:"liquidation_map"` and numeric
`levels:[...]`, with time when actually generated/known, not today's map over
historical prices. Same underlying source should share an evidence group;
never publish Telegram exports, tokens, IDs or private map snapshots in Git.

# Fleet65: 20-market scenario committee — paper only

## Architecture
Three universe analysts rank prior-day quote volume, range near a researcher-defined
3% reference, and absolute prior return. The December archive contains exactly 20
complete markets, so all 20 are retained; this is not a claim they are today's best
or liquid enough for actual execution. The optional local-feed scanner accepts a
larger universe, validates freshness and tick, and requires >=20.

Each market is evaluated on 1/5/15/60/240-minute native aggregated candles.
The 50 existing Python strategy adaptations (including Pandich DR/tape, OB/FVG,
and other existing rules), 12 six-channel mentor hypotheses, and 30 prior video
hypotheses are all run (92 per TF). These are not exact TradingView Pine executions
and the 30-video batch is a prior hypothesis library, not a seventh fully studied channel.
No original Pine or strategy files changed. Each library's votes are normalized;
timeframes vote separately, H1/H4 receive twice the weight. Latest nonzero signal
within 3 closed candles, plus EMA trend. Direction stays fixed for subsequent
entry/exit debate. Three aligned TFs and two aligned libraries required for the
qualified pipeline; ties or weaker votes only enter the forced benchmark.

For each TF generate market, pullback and breakout entries, ATR and structure
invalidation, 2.5/3R final targets, fixed/adaptive exit alternatives. Modeled costs
0.22% round trip, max planned stop risk+cost 1.5%, net reward:risk >=1.5. Candidate
model evaluates up to 30 prior same-UTC-hour daily minute paths; chronological
fit and last 10 validation, positive expectancy both, 10/5 filled samples at least.
A prior-day path is a scenario, not an actual conditional signal backtest forecast.
Choice is in-sample on fit/val, and December has been inspected for other pilots.

The 21 existing role names nominate and compare the two finalists; four roles
abstain without dated news/fundamentals/disclosures. Judge requires >=8 and
majority of participating opinions, risk veto. In historical run these are
deterministic role scores, not actual LLM messages. The Superbrain-style portfolio
uses $300, at most 3 reserved/open slots, 0.5% initial planned risk per ticket and
<=1/3 equity notional, with no borrowing. No real order or broker integration.

Scenario A: hard SL and final TP; adaptive policy takes 25% at 1R, 25% at 2R, rest
at 2.5/3R. Plan B: after **closed** favorable +1R move SL to fee-adjusted entry,
after +2R trail at 1R distance; after adverse -0.5R close past half horizon,
exit at next open. Fixed policy retains these as advice only. Plan C: no fill
within wait -> cancel; end of horizon or UTC day -> close; gap stop uses worse
opening fill. Same-bar ambiguity conservatively stops first. Losing opinions
and alternatives are retained in logs and cited in scenario monitor; no losing
agent may unilaterally widen SL, change direction or size. No guarantee of
coverage of every market path. Minute feed monitor requires explicit paper fill.

## Evaluation output
Historical research results are separate private artifacts, not published in
this repository. The runner exports summary, trades, portfolio and detailed
audit. Do not deploy without a fresh independent validation and actual cost,
funding, depth and margin data. Model calls are opt-in; default is deterministic.
## Reproduce
```sh
python -m orbit.fleet65 --archive /path/to/archive --workers 6
python -m unittest orbit.test_fleet65
```
Archive layout: minute/SYMBOLUSDT-1m-2026-11.zip,
minute_daily/SYMBOLUSDT-1m-2026-12-01.zip through 18, and orbit/universe100.csv.
Artifacts: summary.json, baseline_00utc.json, trades/decisions/portfolio CSVs
and detailed audit JSONL with opinions, alternatives and all library counts.
Full raw candle data stays local due size.

Feed-neutral current research scan (no scheduled polling, no authenticated orders):
```sh
python -m orbit.fleet_live65 --feeds ./feeds --ticks universe100.csv \
  --asof 2026-12-19T00:00:00Z --out fleet_current.json
```
Feed files SYMBOL.csv include ISO UTC open_time and 1,2,3,4,5,7,10 OHLCV columns;
>=30 days contiguous closed minutes and BTC context. 21-role model calls and
Superbrain can be deliberately enabled with `--astra --max-dollars CAP` and
existing provider credentials; no automatic paid calls in this test.
Per-ticket review not activation; portfolio eligibility still required.
Monitor:
```sh
python -m orbit.fleet_monitor65 --state trade_state.json start \
  --plan approved_paper_plan.json --entry ENTRY --time ISO_UTC
python -m orbit.fleet_monitor65 --state trade_state.json ingest < closed_minutes.jsonl
```
Plan file includes plan/opinions/alternatives/symbol, using winner object from
audit. Each bar has UTC start, closed=true and OHLC. State is persistent and
only pre-authorized protective actions apply; actual feed and alerts are not
connected, no live funds. Direction scanner tested prefix invariance on BTC
Dec 1 at all five TFs; 35 targeted tests passed (including risk/phase sequencing,
closed-bar monitor, causal history, stop precedence and old council tests).

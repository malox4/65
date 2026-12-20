# Hierarchical committee — paper research only

Inspired by the committee concept described at
https://www.instagram.com/reel/Dg71mKmA8e_/ (reported results not verified).
This implementation is independent, with no claim of equivalent profitability.

1. **Directional committee:** calculate the existing 50 distinct named rule
   outputs on one symbol and native timeframe, using only closed shared minute
   archives. Each supplies LONG, SHORT or ABSTAIN. Default: 26 of all 50 (not
   merely active votes) must agree. Higher thresholds can be set, e.g.
   42/50 with `--threshold .84`. The votes are correlated, including aggregated
   rules, and do not measure a probability. No agreement -> WAIT; no exit calls.
2. **Exit committee:** keep the winning side fixed. Form ATR and structure stops,
   structure and 2/2.5/3R target alternatives; round to venue tick. Existing
   paper-policy sizing and net RR gate apply, then only positive historical
   bootstrap modeled expectancy is retained. Seven roles nominate a pair and
   rebut against the top two nominations. Each role can choose WAIT in model
   mode. Four votes needed in the runoff; RISK_EXIT WAIT vetoes. No new
   price levels invented by an LLM. Full pair, scores and opinions are included
   in the audit.
3. **Upper review:** the selected unchanged Position and both stages of evidence
   go to the original Desk65, 21-role council (27 with `--mentors`),
   independent judge, budget and risk gates. These may still decline the plan.
   Existing governance requires a verified learning-advice input and journal
   to grant a paper ticket. No broker or real execution.

The new pipeline is opt-in; the old files and default workflows are unchanged.
The first stage runs actual strategy code, not 50 separate paid LLM requests.
The second stage uses deterministic role scoring by default, or 14 structured
LLM opinions when `--astra` is explicitly chosen; the same transport then serves
the upper council. The current upper desk is hourly and uses hourly bootstraps,
even when first-stage signals come from 1/5/10/15/30/240-minute bars.
No partial TP1/TP2/TP3 order management is introduced; the existing Position
has one fixed TP and SL.

## Run
Use UTC open_time and numbered CSV columns 1=open, 2=high, 3=low, 4=close,
5=base volume, 7=quote volume, 10=taker buy quote volume. For the full pipeline
provide at least 60 days of shared, contiguous symbol/BTC minute history.
No automatic network collection; no live fills. The last closed quote is
indicative, not a guaranteed entry. Use the same data provenance for both feeds.

```sh
python -m orbit.committee65 BTC 2026-12-20T12:00:00Z \
  --minute-csv BTC.csv --btc-minute-csv BTC.csv --tick 0.1 --tf 60
python -m unittest orbit.test_committee65
```

Optional: `--mentors --mentor-events PATH --events PATH --learning-advice PATH`
for the mentor and other dated evidence. For actual model calls, configure the
existing Astra provider on the host, then use `--astra --max-dollars CAP`.
With mentors the maximum call count is 70 (14 exit opinions + 55 entry
opinions/judge + 1 treasury), without mentors 58. Requests can fail closed
because of provider limits or budget.

## Verification and limitations
29 targeted tests passed including the new direction, abstention, threshold,
past-only inputs, exit majority and veto, immutable upper handoff and legacy
mentor/governance tests. The actual 50-rule scanner also ran on synthetic
minute OHLCV on all seven TFs; all seven returned WAIT. That is a software
smoke test, not a backtest. No real model calls were made, and no fresh market
data or live order was used. The strict 26/50 threshold can produce few or
zero trades because most distinct strategies emit sparse signals. Any relaxed
threshold must be evaluated on untouched holdout data, not selected to make
more trades appear. Candidate simulation is a heuristic based on historical
hourly bootstrap, not a validated optimal exit or a forecast. The candidate
grid is scored on prior data, so it still requires independent walk-forward
validation including fees, slippage and funding before any real use.

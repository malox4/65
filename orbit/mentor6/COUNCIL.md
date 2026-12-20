# Six mentor roles in the existing Orbit65 entry council

## Scope / evidence provenance
This is an opt-in paper-research experiment on top of the existing mentor6 pilot.
The original 12 rule implementations, 50-rule strategy library, 21-role default
council, prior results and execution code are retained. The sources and limitations
in [README.md](README.md) still apply: 2,423 catalog entries, 89 descriptions,
zero captions; these rules are independently implemented hypotheses, not exact
reconstructions of the speakers' methods.

| Role | Rules |
|---|---|
| MENTOR_ZVEZDIN | retest, false break |
| MENTOR_BROOKS | OB/liquidity, taker-flow proxy, Asia sweep |
| MENTOR_SM_TRADING | POI, sweep confirmation, OTE |
| MENTOR_CRYPTODOHOD | PO3 proxy |
| MENTOR_SMOKE_FX | price action/volume |
| MENTOR_SMARTMONEY | fake BOS, double trap |

The optional entry council now has 27 roles, two rounds (54 opinions), independent
chair (55th call), and treasury (56th call if eligible). Every model sees other
arguments in round two. Mentor claims must cite mentor evidence and their allowed
actions are constrained by their exact-profile evidence. Unsupported views must
abstain. Mentors do not increase the original quorum or rescue rejected plans.
The experiment requires at least one supporting mentor and no rejecting mentor,
on top of the unchanged core quorum, risk veto, governance and paper budget.
The existing governance journal records each role's opinion on paper trade closure
once per ticket and role; future results must never enter prior trust.

## Historical comparisons (existing pilot; not freshly downloaded bars)
20 coins, 1/5/15/30/60/240m, Aug–Dec 18 2026, 5,760 profiles. 0.22% round-trip
cost proxy; no actual fills, spread, funding, market depth or liquidation model.
Separate $300 accounts each month, see original README for assumptions.

| Experiment | Nov equity / closed / wins | Dec equity / closed / wins |
|---|---:|---:|
| Mentor solo | $303.42 / 16 / 6 | $286.72 / 16 / 4 |
| Mentor + 50 legacy rules, no debate | $292.55 / 8 / 2 | $306.08 / 4 / 2 (1 open) |
| Previous mix + online learner | n/a | $293.18 / 2 / 0 |
| New deterministic mentor evidence audit | n/a | 6 candidate timestamps, 0 eligible, WAIT on all |

The last row is a rerun on committed candidate events, NOT a portfolio replay
nor real LLM debate. The stricter frozen prior requires positive fit, October
validation and November PnL with >=30/10/10 samples and at least ten settled
non-overlapping exact-profile shadows with positive PnL. No profile passed that
three-window prior. Do not treat rejecting all trades as profitable performance.
No actual language-model API was called in these tests.

## Run
From repo root:
```sh
python -m orbit.mentor_council65
python -m unittest orbit.test_mentor_council65 orbit.test_entry_council65 orbit.test_governance65 orbit.test_desk65 orbit.test_mentor6
```
The audit is in council_audit.json. For the optional desk entry review, use the
usual review command and additionally supply
`--mentor-minute-csv SYMBOL.csv --mentor-btc-minute-csv BTC.csv --mentor-tick TICK`.
Input CSV: open_time (UTC ISO timestamps) and columns 1=open, 2=high, 3=low,
4=close, 5=base volume, 7=quote volume, 10=taker buy quote volume. At least 60
H4 bars' worth of fresh, contiguous minute candles, with common timestamps,
are required. Open or future candles are discarded. Current mentor triggers
require two confirming old rule families and more support than opposition.
The existing desk is hourly; the optional panel evaluates the six native TFs
at those decision timestamps, not every minute. To actually invoke the model
transport, pass the existing `--astra` opt-in and configure credentials and an
explicit adequate budget in the host environment. No new broker/live execution.
`--mentor-events path.csv.gz` can supply an updated trusted exact-profile shadow
archive using the original events schema; only closed outcomes visible by the
decision time are learned. The Dec 1 prior is intentionally frozen; a new
validated walk-forward snapshot and a shadow data collector are still needed
before deployment. No autonomous market scanner is scheduled by this change.

## Test scope
Unit tests cover the 27 roles, two rounds, 55 fixture model requests, missing
evidence, risk veto, original quorum, closed-bar validation, duplicate/future
shadow outcomes, governance feedback, and archived deterministic replay.
The legacy video30 test that needs the locally stored Nov BTC minute archive
cannot run without that archive. No top-100/gold or 10m real-data test was
performed in this change.

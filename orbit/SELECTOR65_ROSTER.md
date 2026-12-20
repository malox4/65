# Fleet65: reversible paper roster filter

No strategy source was removed. The default 50-rule comparison is unchanged.
Activate the checked Fleet20 roster explicitly with
`--strategy-profile orbit/selector65_fleet20_roster.json` in
`orbit.committee65` or `orbit.selector65_experiment`. The profile is scoped to
this research, not to untested symbols, timeframes, portfolios or exact Pine
implementations, and it does not run live. An abstention from an enabled rule
counts in the denominator; excluded rules do not vote.

## Data and decision rule

The screen uses all 20 archived Fleet65 USD-M markets and decisions every four
hours. Each of the 50 existing Python strategy IDs can cast one direction from
previously closed 1/5/15/60/240m inputs; disagreement across timeframes abstains.
Scenarios have a common four-hour maximum hold and a modeled 0.22% roundtrip drag.
Both long and short use the same fixed exit policy (1% SL, 1.5R TP) or a volatility
policy (3× recent minute ATR, bounded 0.65–1.25% before tick constraints, 2R target).
These are controlled rule-level comparisons rather than the strategy's preferred
exit, actual execution or a claim of independent outcomes across assets.

The screening labels are frozen on two disjoint November splits (10–19 and
20–30, UTC), not on December results. To label repeated negative, each split
and each exit policy needs at least 25 resolved opportunities, 5 UTC dates,
5 distinct coins and mean after-cost outcome below −0.05R. Zero unambiguous
votes in both November segments is a separate dormancy label; it is not a loss.
The active profile excludes only repeated negative rules corroborated by a
separate H1 methodology using fit-only January–August selections and
September–November validation. H1 criteria: at least 5 markets, both sides,
100 resolves, 70% of eligible profile averages negative, weighted mean ≤−0.10R
on each of the all-market and Fleet19 subsets, zero original selection passes.
Those subsets overlap; they are not independent replications. References:
[H1 run](https://github.com/malox4/65/blob/25b856b5ecd833e847fab1ce8c217d1d19bde6b0/orbit/repo50_individual_report.json)
and the accompanying saved `repo50_individual_matrix.csv.gz`. The broad
standalone screen alone does not establish that the vote is harmful in a council.
Insufficient or conflicting evidence is not a reason to disable a rule.
The December 1–19 comparator applies the same 70% of the entire enabled
roster, with deterministic one-per-window selection and uniform paper exits.
It is a retrospective diagnostic, not an independent prospective validation
and not replay of the full entry/TP/SL council pipeline.

Generate the private diagnostics with:
```sh
python -m orbit.selector65_prune --archive /path/to/Fleet65-archives --out /private/output
python -m unittest orbit.test_selector65_prune orbit.test_committee65 orbit.test_selector65_experiment
```
The generated screen includes per-rule counts and after-cost mean R. Do not
publish private historical archives or credentials.

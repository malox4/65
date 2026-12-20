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

## Reproduce the frozen input and paper screen

Use a private archive directory **outside the checkout**. No exchange account,
API keys, local Codex artifacts or third-party mirrors are required:
```sh
ARCHIVE=/path/to/private/Fleet65-archives
python -m orbit.fleet65_archive --archive "$ARCHIVE"
python -m orbit.fleet65_archive --archive "$ARCHIVE" --verify-only
python -m orbit.selector65_prune --archive "$ARCHIVE" --out /path/to/private/output
python -m unittest orbit.test_fleet65_archive orbit.test_selector65_prune orbit.test_committee65 orbit.test_selector65_experiment
```

The downloader fetches [official Binance Vision USD-M minute archives](https://github.com/binance/binance-public-data#futures)
and their adjacent SHA-256 CHECKSUM files. The default covers the 20 tickers
over November 1 through December 19 UTC inclusive: 20 monthly and 380 daily
ZIPs, 1,411,200 minutes. Every archive must have its exact UTC minute grid and
valid OHLCV. Missing dates, checksum mismatches, damaged files and extra market
symbols that would enter the selector fail closed; there is no gap filling.
Valid local files and checksum receipts can be reused, and verify-only never
fetches or writes. Use a fresh directory or move a bad file aside rather than
expecting the downloader to silently replace it.

The original tick table is retrieved at a pinned repository commit and verified
by SHA-256. As in the published run, 1000PEPE uses the documented 1e-8 **research
fallback**, not a claim about current venue price precision. The generated
`fleet65_archive_manifest_2026-12-20.json` records input paths, source URLs,
checksums, tick provenance, and exact coverage without a variable creation time.
Keep it with the archive; pass `--lock /path/to/saved/manifest.json` when
rebuilding in a new directory to reject any upstream archive revisions.
To extend into later completed December UTC dates use the same exclusive
`--evaluation-end YYYY-MM-DD` on both modules; keep the original manifest as
the reproducible reference. The generated screen includes per-rule counts and
after-cost mean R. Do not commit or publish the input archives or results.

## Audit boundary

PR #11 is the research line used for the frozen 40-vs-50 comparison. PR #6
is a separate prototype and is not a merge dependency. Neither supplies
orders, live alerts, or a shared production-engine guarantee. Keep the
original controls and fixed exit assumptions; the December signals already
studied are exploratory. Do not promote or retune the deterministic council,
judge or Superbrain on those results. Candle-derived exits do not simulate
actual fills, depth or funding. Spot `bot.observe` is a separate test and must
not be placed in an apples-to-apples ranking alongside this USD-M run.

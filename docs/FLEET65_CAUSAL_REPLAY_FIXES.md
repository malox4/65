# Causal replay corrections (paper research only)

- An incomplete price path returns OPEN_AT_CUTOFF or ENTRY_PENDING_AT_CUTOFF, NaN net and exit_i=-1. Historical scoring / the settled-ticket CSV pipeline rejects such rows rather than treating them as completed trades. Supply complete archives; no forced cutoff liquidation.
- A scheduled defensive next-open market exit precedes subsequent within-minute extremes, except an adverse opening stop gap. The same ordering applies to the batch simulator and the monitor. No new strategy settings or risk policy.
- Scheduled macro events require an explicit aware known_by_utc <= decision. Missing/invalid/future timestamps abstain. The existing selector65_fed_events.json has no such timestamp; do not fabricate it from retrospective release links. The macro-only arm is untested absent a point-in-time match. Metrics from earlier calendar experiments are not comparable without a corrected replay.
- These fixes do not implement actual exchange orders, full futures costs, new voting policy, or portfolio integration.

Regression checks:
```sh
python -m unittest orbit.test_fleet65 orbit.test_selector65 orbit.test_selector65_experiment orbit.test_selector65_exit orbit.test_selector65_prune orbit.test_committee65 orbit.test_fleet65_archive
```

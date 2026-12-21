# Paper monitor: persistent state and restart contract

The monitor is strictly paper-only and reads public market data. No exchange
credentials or trading endpoints are needed.

## Storage

- Commit the exact collector source, requirements and configuration schema to
  version control before launching; pin the tested commit for each run.
- Store the paper database on a durable writable volume, not beside a temporary
  checkout. Back up the database using SQLite's online backup API (not by copying
  an open WAL database) to owner-controlled private storage.
- Record a run ID, code/config fingerprint, UTC timestamp, data source, completed
  candle timestamp, symbol, scan status, and any failure reason for every scan.
- Record each planned entry, direction, stop, target, rationale and detected-at
  time before the outcome is observable. Use a deterministic unique plan ID
  derived from the strategy, symbol, timeframe and candle timestamp; enforce
  uniqueness in the ledger. Persist open and closed simulated positions,
  execution assumptions and costs. Do not store API keys or balances in Git.
- An unknown or unavailable scan is not a scan with zero signals. Never
  reconstruct a missed live signal as a live entry. Historical replay is a
  separate labelled dataset and run ID.

## Restart and acceptance

1. Start from the pinned collector version and open the existing ledger. If the
   expected ledger is missing, fail closed rather than initialise a fresh account.
2. Verify that the public USD-M feed returns closed candles and validate timestamp
   monotonicity and freshness. Use the same approved symbol/strategy configuration.
3. Admit new paper plans only if observed within the configured live detection
   window. Reconcile existing paper positions against the recorded state.
4. At every scan, commit coverage and state atomically. Write a heartbeat to
   durable storage. The backup runner must use the same deduplication contract.
5. Acceptance: restart the process, confirm the same run ID and ledger remain,
   replay the same scan and verify no duplicate plan or position, then simulate
   a feed outage and verify it is reported as unknown coverage.

An on-demand execution container alone is not proof of continuous monitoring.
A scheduled scan every 30 minutes is not sufficient to cover every 15-minute
candle. Use an always-running host or a verified scheduler at the required
cadence and a durable store. Do not report complete coverage until heartbeat and
scan records establish it.

## Status

This document is the restart and storage specification, not a running deployment.
The previous unversioned night collector cannot be restored from the repository
by this document. Restore or reconstruct its exact strategy implementation,
validate it against reference fixtures, then pass the restart test above
before starting a new prospective paper run. Do not merge unrelated experiments.

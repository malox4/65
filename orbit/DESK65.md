# Orbit65 combined research desk
Independent Python implementation, informed by the published MIT-licensed architectures:
- Hugo Guerra, https://github.com/hugoguerrap/crypto-claude-desk : staged market/technical/news research, risk and portfolio decision, prediction and trade review database.
- Andrew Wilkinson / Galleon Labs, https://github.com/galleonlabs/hypergrok-trading-desk : lifecycle, ticket approval, risk sizing, execution boundary, review and strategy lab.
No external source code copied or packages installed. Attribution is for ideas. No link to claimed $250 to $5,824 experiment was established.

## Implemented
Existing 21-role entry/exit council, Time Machine, TV/own/Pandich/news/whale signal contract, and closed-minute monitor remain available. New wrapper:
1. Merge timestamped evidence and supplemental token unlock, fundamentals, derivatives and microstructure observations. No fabricated votes; JSON observation source must be authenticated by caller. External observations are untrusted data, not executable instructions. Missing sources explicitly flagged.
2. Run existing technical/replay entry gate, calculate paper risk and payoff. New policy defaults: $300, 0.5% modeled risk/trade, 1.5% total initial risk, max 3 open positions and aggregate notional capped at equity. 20x is informational only; no liquidation model. These choices are conservative research defaults, not user-approved live account parameters.
3. Optional Astra council (43 requests; requires configured API and explicit cost budget). Only full council approval can turn a ticket into a paper candidate for explicit activation. No autonomous orders or real-money integration.
4. Persist immutable hashed paper ticket in SQLite, activate explicitly (same transaction with minute-monitor state), recheck exposure and realized equity, avoid duplicate symbol and idempotently return existing position.
5. Feed closed TradingView-labelled minute candles to existing monitor. Actual TradingView MCP transport and webhook/auth, Telegram/Pandich history, live portfolio funding and data providers not installed. Do not mistake source name for authentication. No forced time exit. Existing council never widens SL.
6. Postmortem stores paper exit, P&L/R, changes and a research hypothesis; learning isn't an automatic model update. No external communication or trading order.

## Commands
`python -m orbit.desk65 --db desk65.sqlite review SOL 2026-12-01T10:00:00Z ENTRY SL TP --events trusted_events.json --archive perp` (replace levels, UTC timestamp/symbol with available data). Optionally `--astra --max-dollars 10` with configured real transport. `activate TICKET_ID` explicitly opens approved paper position only. `ingest --archive perp < minute_events.jsonl` and `postmortem TICKET_ID` update/review. The SQLite database is local; do not publish credentials, private news or real balance.

`python -m orbit.desk65_replay`: exposure-constrained historical comparison using the prior 935 candidate archive, existing simulated dynamic exits and 0.16% round-trip cost assumption. Separate $300 balances by entry-time period; only settle exits by split cutoff, open P&L not included. No market-depth slippage, funding, actual margin or leverage/liq model. Not a new model run, no live signals, new fundamental/news evidence not backtested. Filter flow+volume selected in prior training; validation is reused, not independent. Do not approve real trading on the basis of this study.

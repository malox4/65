# Research extension — three December reel concepts

Paper research only; no exchange order endpoints, new deployment, or Telegram send.

- [Reel 1](https://www.instagram.com/reel/DewGKT-Nrpu/): chart-analysis prompt, support/resistance, invalidation and competing directions. Desk65 now embeds a structured research panel into the evidence passed to its existing 21-role debate and judge. No probability is invented from screenshots.
- [Reel 2](https://www.instagram.com/reel/Dg2_U0vOnoX/): QQQ opening 5m candle direction and Stochastic %K (5/3/3) recross 20/80. Author shows 1:10 gross RR and an illustrative 24% win rate; this is not a verified historical result. Our independently implemented session_stoch65 uses candle timestamps, NYC DST, closed-candle signals, at most one candidate per weekday opening, and structure stop through confirmation. These stop rules and next-open entry are reconstruction choices. Replay compares 2/3/5/10R, with modeled 0.16% round-trip fee and 0.02% adverse slippage per fill, conservative stop priority, open/gap states excluded from closed metrics. No time exit by default; optional session-close experiment. Input must be 5-minute OHLC; a 1h archive cannot validate it. For QQQ, caller must supply actual exchange calendar and continuous data as needed; without overnight prices, unresolved overnight positions are marked DATA_GAP, not assigned a fictional fill. Crypto extension is a hypothesis, not the same market mechanism.
- [Reel 3](https://www.instagram.com/reel/DgsmqeXooiS/): [TauricResearch/TradingAgents](https://github.com/TauricResearch/TradingAgents), research framework. Source categories: market chart, news, social sentiment, fundamentals; then bull/bear debate, trader and risk manager. Our research_panel65 is an independently written adaptation: one structured evidence board, explicit missing data, separate bullish/bearish cases, invalidation and target; existing 21 participants, learning assistant, independent judge, risk veto and Superbrain/treasury governance remain. Not a third-party package installation or a duplicate set of votes. No claim of trained agents or verified forecasts.
- Session signals can enter the existing evidence board via as_evidence() with symbol and provenance, expiring after 15 minutes. The existing Desk65 review requires H1 decision timestamps; a separate minute-resolution gate is still required for actual intraday governance at arbitrary 5m signal times. TradingView Pine indicator has research alerts, plots illustrative stop and target at signal close; Pine compiler and live alerts not verified here.
- Source records are caller-validated; timestamps/provenance checks are not authentication. Dedicated social sentiment, Telegram, news and on-chain data were not ingested for the historical replay.

## Reproduce

From repository root: Python 3.11+, numpy, pandas (see requirements-research.txt).
- `python -m unittest discover -s orbit -p 'test_*.py'`
- Export TradingView 5m data to CSV with columns time,open,high,low,close, timezone-aware ISO timestamps; `python -m orbit.session_stoch65 prices.csv --out replay.json`
- Use `--session-exit` to compare a fixed end-of-session exit, not the default.
- TradingView: add orbit/Orbit65_SessionStoch.pine on a 5-minute chart to view closed-bar signals.
- Prior 2026 1h rule-governance archive benchmark (92 symbols, 65 closed trades, 28 winners, start $300, realized $299.8468; no model API and no real orders) is documented in YEAR65.md. It predates this extension; must not be passed off as a 5m test or proof of profitability.

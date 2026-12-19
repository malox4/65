# Council65 (paper research)
Ten explicit, evidence-bound roles: 1h, 4h, 1d, bullish advocate, bearish
advocate, minute scalper, skeptic, risk manager, structure and news/flow.
Each states directional evidence and receives opposing arguments. The
risk-checked deterministic chair neither moves the entry nor widens the SL.
It may extend the TP if near the target with adequate favorable progress,
multi-frame agreement and protected gains. It may tighten SL/TP on sufficient
opposition. All changes take effect only after a candle completes. Existing
SL/TP always checked first, stop priority on ambiguous OHLC. No time-based
exit in the council or fixed-open policy; 12h retained only as comparison.

Optional `debate_llm65.debate` executes 10 first opinions, 10 replies to the
other nine opinions, then a chair through a host-supplied model transport.
No external model was called in the test; the protocol was tested using a stub.
The chair can confirm or veto the deterministic proposed modification, never
invent executable levels or bypass its risk guard. If model transport fails,
retain previous levels. This optional synchronous transport is not suitable
for a webhook's request thread; production needs asynchronous queue and
freshness check before applying any model result.

## Paper monitor
`python -m orbit.live_council65 --db council.sqlite open BTC 2026-12-20T00:00:00Z 100 99 103`
prints an id. Feed closed minute JSON lines on stdin using:
`python -m orbit.live_council65 --db council.sqlite ingest --archive perp`.
Fields: id, start (UTC minute open), source ("TradingView"), closed (true),
open, high, low, close. Only use trusted, authenticated feed at production
boundary; the source field is a label and **not authentication**. Missing
or conflicting candles rejected, duplicates idempotent, positions and
all accepted decisions persisted transactionally in SQLite. Uses prior
hourly archive only and fully completed minute aggregates. Minute role
activates with 21 observed minute closes; news role abstains (no news feed).
No actual TradingView subscription, webhook listener, deployment, Telegram
notification or order placement is bundled. Older watch24 is unchanged.
No credentials required. The existing REST adapter supports `review_time`
to replay a historical open position between entry and completed hour;
the original forecast's 12h is just the forecast window.

## Historical test
`python -m orbit.council65` evaluates the same 142 archived entry plans with
three policies. The 12-hour baseline, no-timeout fixed levels and no-timeout
council all closed within available history. The 30-trade check split is
negative across all three. No optimized settings or validated profitable edge.
Only H1/H4/D1 and historical price features; no genuine minute/news evidence,
no LLM calls, funding, portfolio liquidation, or additional slippage model.
Results % initial notional, modeled round-trip costs 0.16%, no leverage.

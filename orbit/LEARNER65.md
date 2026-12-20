# Learner65: contextual walk-forward paper research
Original implementation; no live order, API cost or actual news/Pandich event records. Run from root:
- python -m orbit.learner65 --archive perp
- python -m orbit.learner65 --reuse --guarded
- python -m orbit.learner65_review
- python -m unittest discover -s orbit -p 'test*65.py'

Frozen 935 H1 sweep opportunities plus first eligible independent EMA recross per UTC month per archived symbol; 1,529 evaluable opportunities across 85 coins, 7,243 valid alternative plans. Original plan, ATR and structure candidates (separate stops/targets each way). Closed-hour input, next-hour-open modeled fill, existing dynamic council (rules not LLM), no forced timeout, stop first on ambiguous bars, fee assumption .16% round trip. MFE/MAE are full candle envelopes, not order of intrabar events. No funding, actual depth, slippage, margin liquidation, news or actual TV/Pandich historical alerts. H1 only. Counterfactual shadow trades are not actual executions.

Learner learns from earlier fully resolved shadow labels only, with direction-relative context and shrinkage, heuristic uncertainty penalty (not calibrated probability). 35+ prior samples, 20 effective neighbors, positive conservative score and win estimate threshold. Learns continuously. The 45-day rolling guarded version adds confirmation of reversal (flow and >=2 agreeing frames) and confirmation for original side (flow or >=2 frames). Guarded version motivated AFTER seeing v1 results; same data evaluation is exploratory, not an independent test. Do not deploy.

Paper account caps from Desk65: $300 separate per split, 0.5% nominal risk/trade, <=1.5% aggregate, <=3 positions, aggregate notional <=equity, no applied leverage. Realized equity only, positions still open at cutoff excluded from realized P&L. V1/v2 chosen opportunities differ from portfolio-admitted trades. Each period starts at $300.
V1 check/train/val/dec ending $259.27/$305.47/$271.40/$294.12; guarded $301.25/$300.11/$314.59/$298.54. Baseline $251.29/$265.01/$298.23/$308.26. Guarded val 38 portfolio-closed positions; December 16 positions and loss. Not evidence of robust profits.

933 original-plan losses; 543 initial stops, 365 adjusted stops, 25 target exits negative after management/fees; 819 did not reach 1R favorable range, 114 gave back favorable range. 586 had profitable opposite shadow; 104 had profitable same-side alternative (can overlap). Hindsight-only, not a causal explanation or signal. V1 selected 213 losing opportunities. Review all rows, not just winners.

learning_advice65.advise rebuilds a guarded as-of advisory from archived shadow rows; can supply returned candidate-matched JSON to desk65 review --learning-advice. Optional evidence for existing 21-role council; never bypasses risk gates, never approves real orders. Does not autonomously fetch data, execute trades, retrain an LLM, or run continuously. Runtime can regenerate detailed CSVs locally; compact published audit CSVs include all decisions and original-plan loss reviews. Fresh chronological data and authentic timestamped external events required.

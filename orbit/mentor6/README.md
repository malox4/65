# Mentor6 — independent research pilot (2026-12-20)
Paper only. Original strategy modules, existing judge/council, Telegram and execution code unchanged.
Archive: Binance public futures 1m OHLCV, 20 symbols selected previously, Aug 1–Dec 18 2026 UTC. No funding, spread realization, exchange liquidation or true market depth; round-trip expense assumption 0.22%. Next minute open after fully closed signal bar; conservative SL first if SL/TP touched same minute. $300 start each test month, $400 notional per position ($20 margin x20); max 3 positions, 2% planned trade / 3% aggregate risk (not guaranteed loss limits), original cross stress proxy. Fixed 1.2 ATR with 0.56% minimum, gross 2.5R exit; no fixed time exit. The author's exact exits are NOT reconstructed.

## Source coverage
- 2,423 unique video catalog entries across six handles in catalog.csv.gz, not exhaustive; continuation pagination ended or repeated.
- 89 useful public video descriptions successfully retrieved, 0 captions retrieved in this run (YouTube IP block); no full audiovisual viewing. Catalog marks coverage individually. Source descriptions are not reproduced.
- Zvezdin: https://www.youtube.com/watch?v=NkeW-C3LCdE ; https://www.youtube.com/watch?v=uAVBl4mSPHM ; https://zvezdin-software.ru/kak-torgovat-lozhnyj-proboj/
- Brooks: https://www.youtube.com/watch?v=3fytD4u5fA4 ; https://www.youtube.com/watch?v=Q28uZVxd-MM ; https://www.youtube.com/watch?v=mIqMvwkpGDM ; https://www.youtube.com/watch?v=_d8A6Tt7TFk
- SM Trader: https://smart-money.trading/tochki-vhoda-torgovye-setapy/ ; https://smart-money.trading/premium-discount-ote/ ; https://smart-money.trading/ready-to-use-smart-money-strategy/
- CryptoDohod: https://www.youtube.com/watch?v=6xIo6zIzkMs ; https://www.youtube.com/watch?v=33hT2VfRpSM
- Smoke FX: https://www.youtube.com/@smoke_fx ; https://rutube.ru/channel/52171928/
- Smart Money: https://www.youtube.com/watch?v=JfbX0w41FXY ; https://www.youtube.com/watch?v=mOh5UiEhBpA
All code rules are independent approximations; not a replication of author performance. Session times are researcher-defined UTC conventions; taker volume is not footprint/volume profile, proprietary IQTrend unavailable, no whale/news timestamps. POI is represented by closed higher-frame trend and locally observable OB/FVG proxy, not exact discretionary M15 POI, M1 limit entry. No anti-martingale/high-risk deposit acceleration tested.

## Three modes
1. 12 mentor hypotheses only, exact coin / TF / side, six TFs.
2. Same 12 plus confirmation from existing unmodified fifty() strategy output, grouped into eight families (>=2 same direction and more support than opposite; recent 3 bars). No debate.
3. Same mix plus independent causal evidence learner. Learns non-overlapping shadow outcomes only after close, exact profile. Gate requires 10 closed shadow outcomes with positive cumulative PnL. Frozen learned_memory excludes December metrics and includes all 5,760 prior profile records. This adapter is not yet wired into the live 21-role council; no LLM debate or real trading. No passed profile in frozen three-window memory. The online gate still admitted two losing December trades, demonstrating a weakness of short-memory positive-PnL gates; do not deploy.

## Results
Fit Aug 3–Sep 30, validation October, frozen profile selection: >=30 fit trades / >=10 validation trades and positive PnL both. Nov and Dec paper portfolio separately start at $300. Months have no carried positions between them. Raw profile totals overlap and are not portfolio returns. Multiple hypothesis testing and reuse of previously inspected historical data means no independent fresh holdout.
- Mentor only: Nov $303.42 (16 closed, 6 wins), Dec $286.72 (16 closed, 4 wins).
- Mix: Nov $292.55 (8 closed, 2 wins), Dec $306.08 equity (4 closed, 2 wins, 1 open).
- Mix + online learner: Dec $293.18 (2 closed, zero wins).
- AAVE 15m long mentor retest + existing family support: only mix profile validated fit & October; negative November. AVAX 15m long standalone and ATOM 15m short flow proxy validated first two windows but negative December. No 1000PEPE passes.
- All 5,760 profiles and individual period metrics in profiles.csv.gz. No robust profitable rule found. No real recommendation.

## Reproduction
Run from repo root with local archive as above: python -m orbit.mentor6 ; python -m orbit.mentor6_report ; python -m unittest orbit.test_mentor6.

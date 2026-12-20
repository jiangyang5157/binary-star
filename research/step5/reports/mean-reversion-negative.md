# BTC 720d — mean-reversion search: no quality asset (negative evidence, 2026-12-21)

Research only; no live. Same canonical BTC 720d (69,398 obs, VA84), 15m execution, next-open market/limit, fixed SL/TP, 48h, fee 0.075%/side, one-position.

## Hypothesis families tested (after fixing next-open lookahead)

| family | what was tried | result |
|---|---|---|
| micro RSI extremes | RSI7/14 <25/30/35, >70/75/80; range/mix/all; targets 0.4–2R; stops 1–3 ATR | negative |
| macro RSI extremes | 1h RSI14/7 oversold/overbought; 48h | tiny subsets only; broadly negative |
| Bollinger fade | 2σ close-back-inside, limit at band, RSI+BB; range/mix/all | strongly negative |
| VP edge rejection | macro VAH rejection short / VAL reclaim long; limit/market; range/mix/all | negative |
| prior-day high/low sweep | touch PD high/low, close back inside; long/short | negative |
| swing / rolling high-low sweep | 20/40-bar high/low touch+reclaim | negative |
| VWAP fade | 6h/24h VWAP distance 1–2.5 ATR; range/mix/all | negative |
| CVD divergence | price strength/weakness with opposing CVD ratio | negative |
| wick rejection | lower/upper wick >30–60% + close direction | negative |
| range EMA21 fade | mixed/range, close below/above EMA21+RSI | strongly negative |
| low-vol / compression fade | ATR percentile<25/50, compressing, RSI7 extremes | strongly negative |
| macro oversold long | 1h RSI14<15/20/25/30, market, stops 1–3, targets 0.4–3R | best n17 +3.49R (too small), broadly negative |

Approximately 4,000+ configurations were evaluated in the `explore1/2/3/4/5/6/7/8/9/10/11` scripts; **none produced a replicable quality asset**.

## Key observations

- Configurations with high win rate do exist (60–74%), but their PF is <1 after fee and SL: e.g. RSI<20, stop 2 ATR, target 0.4R: n116, win 74.1%, PF **0.72**, net −9.23R.
- The few positive macro-oversold long subsets have n≤17 and no consistent early/current/val support (e.g. h_rsi14<15 s1.0 t3.0: n17 +3.49R, early +4.41 but current −0.93; PF1.27).
- Mean reversion after sweeps/BB/RSI failed on both long and short; no robust high-win/small-R edge at 15m in this dataset.
- Conclusion for now: **do not force a mean-reversion asset**. Keep searching only with a genuinely new hypothesis (new data dimension/regime), not more RSI/BB threshold tuning. Trend asset remains the only Step5 quality asset.
- No live binding/orders; old candidates not used as benchmarks.

## Files

- `explore*.py` and `data/explore*_results.csv` (local) — experiment records.
- `docs/notes/strategy-reset-2026-12.md`
- Trend asset: `research/step5/reports/btc-trend-pullback-limit.md`


## Additional combined-flow tests (explore12)

Added CVD-state/taker-buy/wick-confirmed oversold/overbought combinations across all/range/up/bull regimes (4,656 configs). 16 positive subsets only, all weak/low-PF: best n145 +7.96R PF1.10 avg .055 win 48.3%; high-win subsets still PF<1 (e.g. win 74.4%, PF0.90, net −1.01R). No high-win/small-R replicable asset; not promoted.


## Update (2026-12-21): short-only exhaustion asset found — then ARCHIVED

**Archived by user decision 2026-12-21**; see `research/step5/archive/cvd-divergence-short/`. Not active; not productionized. Historical details below:

Follow-up new-extreme + flow-divergence tests found one **short-only** mean-reversion/exhaustion asset: **BTC CVD Divergence Short** (new 40-bar high + CVD bear + upper wick≥0.3; short next open; 4ATR SL; 2.5R TP). n63, +21.996R, PF1.59, DD−8.94, early +13.49/current +8.50, 6/8 quarters positive. It is **not high-win/small-R** (win 47.6%, target 2.5R); the high-win/small-R mean-reversion objective remains unmet. Report `btc-cvd-divergence-short.md`; long mirror negative. The ~4,000+ negative tests above remain valid for those families; no forced high-win MR.

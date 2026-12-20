# Strategy reset — 2026-12-20

## Decision

Old three candidates (BTC VP 4R, XAUT VP union, B0) are **history / experience only** — not required benchmarks, not live. Restart BTC 720d research with new hypotheses.

## Scope / constraints

- BTCUSDT first; XAUT later as second market.
- 15m decision, 1h macro structure; canonical data `data_15m_720d` (69,398 obs, 2024-12-26 23:45 → 2026-12-19 21:00 UTC); VA84 canonical; macro VP 1h×336 only; micro 15m execution.
- One-position/busy; market or limit entries; fixed SL/TP; 48h timeout; fee 0.075%/side; BTC stop slippage buffer 10 USD; no 5m/partial/trailing; **no live binding/orders**.
- Goal: long + short, multiple strategies; trend-following (low win / large R) and mean-reversion (high win / small R) as separate versions; keep every quality strategy as a research asset.
- All 720d may be used for diagnosis and hypothesis design. There is **no true out-of-sample BTC period left** after using all 720d; report early/current, quarterly and walk-forward-style period checks, and treat forward/paper as the final confirmation.

## Protocol

- Diagnose all 720d: regimes, forward returns, positioning/CVD/RSI/VP/BB; no parameter tuning before hypothesis.
- Separate the two styles; each candidate must stand on its own.
- Record candidates as `research/step5/` assets with config, report, JSON.
- Acceptance for a trend asset (working gate): net>0 and gross>fee; PF≥1.5; both long and short positive; early 360d and current 360d both positive; majority of quarters positive; DD considered in R and at 0.5% risk/trade.
- Mean reversion: separately seek high-win/small-R; do not merge with trend candidates.
- No live until research asset + productionization + paper/forward.

## Diagnoses (all 720d)

- Simple 15m breakouts/pullbacks with market next-open entry and tight stops-fail after fee; many look good only with lookahead (entry at signal bar open) — fixed in lab.
- Macro trend has longer-horizon edge: aligned_up H192 +0.94 ATR, aligned_down −0.63; macro stack bullish H192 +1.50; macro up H96 +0.30; down −0.39.
- Range/RSI/BB/VP-rejection mean-reversion variants tested (≈1,400 configs) were negative after fee/stops; **no mean-reversion asset yet**.
- **Key trend hypothesis**: in a confirmed macro EMA stack, buy/sell a pullback to the 15m EMA21 with a **limit** order, wide stop (2.5 ATR) and large target (6R): low win / large R, both sides.

## Assets

### BTC Trend Pullback Limit (trend-following, long+short)

- Rules: macro alignment bullish_stack/bearish_stack; price above/below EMA200 & EMA55; RSI14 <50/>50; close above/below EMA21; **limit at EMA21**; stop 2.5×ATR; target 6R; pending 120m; 48h; macro_trending filter.
- n49 (long21/short28), full **+33.876R**, gross 47.744, fee 13.868, avg +0.691, win 32.7%, PF 1.85, maxDD −14.34R (≈7.2% at 0.5% risk); dev +33.679/val +0.197; early 360d +16.76/current +17.12; quarters 7/8 positive (2025Q3 −7.13); long +11.33, short +22.55.
- Status: **quality research candidate, trend style**; all-720d research so period checks are not a true holdout; no live.
- Report `research/step5/reports/btc-trend-pullback-limit.md`; config `research/step5/configs/btc_trend_pullback_limit_trending.yaml`.

### Mean reversion

- **No quality asset found yet.** After next-open lookahead fix, ~4,000 configs across micro/macro RSI, BB, VP rejection, PD/sweep, VWAP, CVD, wick, range EMA, low-vol, macro oversold were tested; none has replicable positive edge (high-win variants PF<1). See `research/step5/reports/mean-reversion-negative.md`. Do not force; only continue with genuinely new hypothesis.


### BTC CVD Divergence Short (ARCHIVED 2026-12-21; not active)

**Archived by user decision** — lower quality than Trend; short-only; not high-win/small-R. Files moved to `research/step5/archive/cvd-divergence-short/`; do not productionize/live. Historical details below kept for audit.

- Rules: new 40-bar high (previous 40 highs) + micro CVD bear + upper wick≥0.3; short next open; SL 4×ATR; TP 2.5R; 48h; one-position.
- n63, +21.996R, avg .349, win 47.6%, PF1.59, maxDD −8.94R; early +13.49/current +8.50; val +3.26 (n3); 6/8 quarters positive (Q1'26 −4.17).
- **Short-only**, not high-win/small-R; high-win/small-R mean reversion still not found; long mirror negative.
- Report `research/step5/reports/btc-cvd-divergence-short.md`; config `research/step5/configs/btc_extreme_cvd_short_wick.yaml`; strategy `research/step5/strategies/extreme_cvd_short.py`.


## Live binding (2026-12-21 user request)

- BTCUSDT binding set to `trend_pullback_limit` / `btc_trend_pullback_limit_r1` in `config/strategy_decision.yaml`.
- Production evaluator `src/pipeline/strategy_decision/trend_pullback_limit.py`; release `config/strategies/btc_trend_pullback_limit_r1.yaml`.
- Production entry parity vs research: 69/69 enter signals on 720d; `config_validate` 0/0; tests pass.
- XAUT binding unchanged (`ema_trend` / `ema_macro_trend_xaut_v1`); live cycle remains 15m.
- **No live loop/start; no orders placed.** Full 720d paper replay not completed (slow O(n^2) source); pending. Paper/forward validation still recommended.
- BTC CVD Divergence Short archived; not active.
- Continue high-win/small-R 720d research in parallel; not a blocker.

## Timeout horizon (2026-12-21): 72h research/audit; live no timeout

**Applied:** 72h single source in release `config/strategies/btc_trend_pullback_limit_r1.yaml` (`audit_timeout_macro_bars: 72`); research sequence config references that release and no longer duplicates 72; `research_audit` resolves explicit CLI > config > release > profile (hard-coded 48 fallback removed); release override propagated in `_resolve_binding`; profile 48 remains default for XAUT/old strategies without override; live remains SL/TP only (no position timeout). Trend report updated to 72h: n49 +40.395R, PF1.99, DD−14.33; dev+33.203/val+7.192; early+18.60/current+21.79; WF fixed OOS n36 +21.27 PF1.66; WF-selected n40 +22.01 PF1.59.

## Timeout sensitivity (2026-12-21)

Exact 24h-multiple sweep for Trend: 48h +33.88R (PF1.85), 72h **+40.39R (PF1.99, same DD−14.33)**, 96h +38.44R (PF1.91); 168h +41.44R. 72h is best balance; same-720d post-hoc — pre-register, do not switch live solely on this. Live no position timeout accepted; research/audit horizon only. Report `research/step5/reports/btc-timeout-sensitivity.md`.

# BTCUSDT — Trend Pullback Limit (trend-following, long+short) — research asset / BTC live binding

- Date: 2026-12-21 (NZ)
- Data: canonical **BTC 720d** `data_15m_720d`, 69,398 obs (2024-12-26 23:45 → 2026-12-19 21:00 UTC), VA84, macro 1h×336.
- Status: **research asset; BTC live binding set to `btc_trend_pullback_limit_r1`**; live exits only SL/TP (no position timeout); no live loop/orders started by research; full paper replay pending. All 720d used for diagnosis; period splits are robustness checks, not pristine OOS.
- **Research/audit horizon: 72h** — single source: release `config/strategies/btc_trend_pullback_limit_r1.yaml` `audit_timeout_macro_bars: 72`; `research_audit` reads release; research sequence config has no duplicate; profile remains 48 for other strategies. Audit horizon only, **not** a live exit rule.

## Rules

1. Macro regime: 1h EMA alignment `bullish_stack` (long) / `bearish_stack` (short); additionally `macro_trending` flag (1h trend state) is required.
2. Direction filter: long price > micro EMA200 and > EMA55; short price < EMA200 and < EMA55.
3. Pullback: long RSI14 < 50 and close > EMA21; short RSI14 > 50 and close < EMA21.
4. **Entry: LIMIT at micro EMA21**; pending timeout 120 min; if not touched within 120m, order expires (busy).
5. SL = 2.5 × micro ATR from limit; TP = 6R (TP distance = 6 × stop distance); one-position; no 5m/partial/trailing.
6. Exit: fixed SL/TP; **live no timeout**. Research/audit applies 72h horizon (`--timeout-hours`/`audit_timeout_macro_bars`); fee 0.075%/side; BTC stop slippage buffer 10 USD.

## Results (research audit; 72h horizon; fee 0.075%/side)

| period | n | net R | gross R | fee R | avg R | win | PF | maxDD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| dev (<2026-10-16) | 46 | +33.203 | +46.445 | 13.243 | +0.722 | 30.4% | 1.84 | −14.33 |
| val (>=2026-10-16) | 3 | +7.192 | +7.817 | 0.625 | +2.397 | 66.7% | 7.41 | −1.12 |
| **full 720d** | **49** | **+40.395** | **+54.263** | **13.868** | **+0.824** | **32.7%** | **1.99** | **−14.33** |

- early 360d (2024-12→2025-12): n23 **+18.60R**; current 360d (2025-12→2026-12): n26 **+21.79R**.
- **By side**: long n21 **+13.93R** (PF1.71), short n28 **+26.47R** (PF2.26) — **both sides positive**.
- Quarter: Q1'25 +6.71, Q2'25 +11.82, **Q3'25 −7.13**, Q4'25 +5.56, Q1'26 +13.41, Q2'26 +2.06, Q3'26 +0.77, Q4'26 +7.19 → **7/8 positive**.
- TP/SL/TO 14/32/3; avg hold 66 bars (~16.6h); risk 0.5%/trade → maxDD −14.33R ≈ −7.2% equity (research).
- gross > fee; no lookahead: observation at ts uses last closed bar; limit entry on next bars; SL-before-TP; gap stop+slip; timeout as audit.
- **Live binding**: `config/strategy_decision.yaml` BTC → `trend_pullback_limit` / `btc_trend_pullback_limit_r1`; XAUT unchanged. Live has no position timeout; only SL/TP (and 120m pending-limit expiry). No live loop/orders started; paper replay pending.

## Variants / selection context

- Without `macro_trending`: n57, PF1.67, DD−8.2R (lab; 48h) — older variant; not chosen.
- With `macro_trending`: n49, PF1.99 (72h), DD−14.33R; better PF; both sides positive; val small positive.
- Stop/target: s2.5/t6 core; s3.5/t6 with ER-filter subset fewer trades; not chosen.
- All 720d diagnosis: simple market breakout/tight-stop and mean-reversion variants failed after next-open entry corrected; see `explore*.py`/`data/explore*_results.csv`.

## Caveats

- n49, win 32.7% — low win / large R trend profile; DD −14.33R; Q3'25 −7.13R; 2026Q2/Q3 weak.
- **All 720d used to discover this; no pristine OOS.** Early/current/quarter are robustness only; forward/paper needed.
- Short side contributes more; long side positive but thin (n21 +13.93R).
- Limit at EMA21 + 120m pending: 69 enters, 19 busy, 50 filled (49 closed + 1 open). Need paper fill validation.
- Live no timeout accepted; 72h is research/audit horizon only; do not describe live as 72h timeout.
- Live binding set by user request; not live-validated; full paper replay pending.

## Files / reproduce

- strategy: `research/step5/strategies/trend_pullback_limit.py:trend_pullback_limit` (research) / production `src/pipeline/strategy_decision/trend_pullback_limit.py`
- config: `research/step5/configs/btc_trend_pullback_limit_trending.yaml`; release `config/strategies/btc_trend_pullback_limit_r1.yaml`; binding `config/strategy_decision.yaml`
- audit JSON: `research/step5/reports/btc-trend-pullback-limit.json`
- CLI:
  ```bash
  python3 scripts/research_audit.py --root data_15m_720d --symbol BTCUSDT \
    --config research/step5/configs/btc_trend_pullback_limit_trending.yaml \
    --sequence-strategy research/step5/strategies/trend_pullback_limit.py:trend_pullback_limit \
    --split all --out /tmp/btc_tpl.md --json-out /tmp/btc_tpl.json
  ```
  (defaults via release `btc_trend_pullback_limit_r1` `audit_timeout_macro_bars: 72`; explicit `--timeout-hours` overrides)

## Expanding-window walk-forward (72h research horizon)

`walkforward.py`: expanding train from 2024-12-27; test quarters 2025Q3–2026Q4; parameter grid (rsi 45/55,48/52,50/50,52/48; stop 2.5/3.5; target 5/6/8; macro_trending false/true). Training picks best net R with n≥8; test is next quarter.

| test fold | selected params | test n | test net R | test PF |
|---|---|---:|---:|---:|
| 2025Q3 | rsi50/50 s2.5 t6 no-trending | 5 | −7.176 | 0.00 |
| 2025Q4 | rsi50/50 s2.5 t6 no-trending | 6 | +5.643 | 2.11 |
| 2026Q1 | rsi50/50 s2.5 t6 no-trending | 6 | +13.788 | 5.06 |
| 2026Q2 | rsi50/50 s2.5 t6 no-trending | 12 | +7.775 | 1.75 |
| 2026Q3 | rsi50/50 s2.5 t6 no-trending | 7 | −3.752 | 0.56 |
| 2026Q4 | rsi50/50 s2.5 t6 no-trending | 4 | +5.733 | 3.05 |

- **Fixed current candidate** across folds: n36 **+21.27R**, avg +0.591, PF **1.66**, maxDD −10.6R; Q3'25 −7.18, Q4'25 +5.64, Q1'26 +13.79, Q2'26 +2.12, Q3'26 −0.51, Q4'26 +7.41.
- **Walk-forward-selected** aggregate: n40 **+22.01R**, avg +0.550, PF **1.59**, DD −10.6R.
- Interpretation: positive over the walk-forward test period, but Q3'25 is a clear bad quarter and 2026Q3 is negative; edge is not uniform. Candidate remains research asset; all-720d design used; forward/paper needed.

## Timeout sensitivity

See `btc-timeout-sensitivity.md` (exact 24h-multiple sweep): **72h is the chosen/default horizon** (+40.395R, PF1.99, same DD); 96h close (+38.44R); 48h +33.88R; 168h +41.44R but lower dev. Post-hoc same-720d evidence; do not tune further on 720d; live no position timeout.

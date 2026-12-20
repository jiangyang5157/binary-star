# BTCUSDT 15m — Macro Pullback v1（research candidate）

- Date: 2026-12-20 (NZ)
- Data: `data_15m/BTCUSDT/observation` (15m grid, `15m_1h_m15`, micro 15m × 1 → **15m decision**, macro 1h)
- Window: 2025-12-24 → 2026-12-19 (360d, 34,564 observations)
- Semantics: one-position / one-owner; market entry at **next 15m open**; fixed SL/TP; no trailing; fee **0.075% taker × 2** (Binance Spot Margin taker 0.1% × BNB 25% discount; actual, user-confirmed) + `sl_slippage_buffer` (BTC 10 USD); timeout 48h = profile `audit.timeout_macro_bars=48`; no overlap.
- Status: **research candidate only — NOT live-bound**; current BTC binding remains `ema_adx_band_btc_v1`; no live server started.

## 1. Hypothesis

15m EMA/ADX breakout on BTC is noisy and fee-heavy. The edge tested here is **pullback in a confirmed higher-timeframe trend**:

- 1h macro EMA stack (`EMA8 > EMA21 > EMA55` = bullish_stack / inverse = bearish_stack) defines the dominant side;
- price must be on the right side of EMA200 and EMA55 (don't fight the larger trend);
- 15m RSI and location vs EMA21 identify a **short-term pullback** (not a breakout);
- fixed 3×ATR stop, 4R target; 48h audit timeout; no discretionary exit.

## 2. Rules (`macro_pullback`)

Config: `config/strategies/macro_pullback_btc_v1.yaml` / research flat: `research/step4/base/strategy_decision.macro_pullback_btc_v1.yaml`

| | Long | Short |
|---|---|---|
| macro 1h alignment | `bullish_stack` | `bearish_stack` |
| micro 15m price | `close > EMA200` and `close > EMA55` | `close < EMA200` and `close < EMA55` |
| micro RSI14 | `< 40` | `> 60` |
| pullback location | `close <= EMA21` | `close >= EMA21` |
| entry | market, next 15m open (`entry_ref = signal close`) | same |
| initial stop | `entry_ref − 3×ATR14` | `entry_ref + 3×ATR14` |
| target | `entry_ref + 4 × risk` | `entry_ref − 4 × risk` |
| timeout | 48h (live audit horizon) | same |
| sides | both | both (long and short are NOT forced symmetric in sample) |

No VP / levels / LLM / read; no trailing, no partial, no add, no reverse. Existing one-position/owner/busy, OCO, ledger and risk checks unchanged.

## 3. Results — live-audit semantics (48h timeout)

One-position; busy signals skipped. Source: observation features + 15m raw simulation with the exact cost/fee/slippage/timeout semantics.

| period | n | net R | avg R | win | PF | maxDD R | TP / SL / timeout | busy skipped |
|---|---:|---:|---:|---:|---:|---:|---|---:|
| dev (`< 2026-10-16`) | 6 | **+7.249** | +1.208 | 66.7% | 4.02 | -1.25 | 2 / 2 / 2 | 5 |
| val (`>= 2026-10-16`) | 5 | **+7.419** | +1.484 | 80.0% | 6.84 | -1.27 | 2 / 1 / 2 | 2 |
| **full 360d** | **11** | **+14.668** | **+1.333** | **72.7%** | **4.99** | **-2.43** | 4 / 3 / 4 | 7 |

- gross R = +17.002; fee R = 2.334 (at 0.075%/side); worst trade = −1.269R; avg hold ~120.5 bars (~30h).
- enter signals = 18 (long 8, short 10); accepted closed = 11; signal fill = 61.1%; all 11 accepted filled (market); no open_end.
- Long/short (no-timeout research audit, same trades): long n=4 net +4.740R; short n=7 net +10.594R — both sides positive, but short side dominates and long sample is only 4.

### Research audit without timeout (same observations; integrity checks)

Run: `scripts/step4_strategy_audit.py --root data_15m ... --split full|dev|val`. This harness uses the same fees/slippage but **does not apply the 48h audit timeout**, so some long-hold trades run to SL/TP; it is useful for integrity/funnel checks, not the live P&L.

| period | n | net R | avg R | win | PF | maxDD R | TP / SL |
|---|---:|---:|---:|---:|---:|---:|---|
| dev | 6 | +7.132 | +1.189 | 50.0% | 3.04 | -1.25 | 3 / 3 |
| val | 5 | +8.980 | +1.796 | 60.0% | 4.74 | -2.40 | 3 / 2 |
| full | 11 | +16.112 | +1.465 | 54.5% | 3.73 | -3.56 | 6 / 5 |

All integrity checks passed: funnel, no overlap, market fill next-bar-open, SL/TP direction, R/fee/gross recompute, no lookahead. `step4_strategy_audit` reports `enter=18, busy=7, filled=11` for full.

Timeout sensitivity (fee 0.075%/side): 96h gives full +20.126R / val +10.759R; 48h gives +14.668R / val +7.419R. The candidate is **timeout-sensitive**; 48h is the current live audit horizon and the headline number uses it.

## 4. Baseline — old BTC strategy on 15m

Old `ema_adx_band_btc_v1` (designed on the old 30m grid) run on the new 15m observations with the same audit harness:

- n=23; net **+0.803R**; avg +0.035R; win 43.5%; PF 1.05; maxDD -8.32R; fee 5.81R; TP/SL 10/13; enter 35 / busy 12.
- Its historical +19.6R 720d result belongs to the old 30m root (now deleted); it does **not** carry to 15m. New candidate is a clear improvement on 360d 15m: +14.67R (48h, 0.075% fee) vs +0.80R (old baseline at 0.1% fee), avg 1.33R vs 0.035R, DD -2.43R vs -8.32R.

## 5. Robustness / caveats

- **Small sample**: 11 accepted fills in 360d (~0.9/month); val only 5. OOS positive, but not statistically strong; forward/paper is required before live.
- **dev vs val**: dev = earlier 296d (`2025-12-24` → `<2026-10-16`); val = last ~64d (`>=2026-10-16` → `2026-12-19`); split is temporal, not random. The candidate search did inspect full/raw history, so **val is a temporal consistency check, not a pristine untouched holdout**; true OOS is only future/paper/forward.
- **Candidate search risk**: many rule families were scanned; this is the best surviving hypothesis, not a pre-registered single test. The raw 720d proxy for the same rule is positive (n=34, net ~+20.6R, avg ~0.61R, DD ~-3.8R) but uses independently computed raw features, not the 720d observation audit; it is directional only. 720d 15m observations were not built.
- **Parameter sensitivity**: RSI 40/60 + 3ATR/4R is a narrow region; RSI 45 produces many low-quality trades and loses. Do not tune on val/OOS.
- **Timeout**: 48h; 4 of 11 full trades expire at timeout; allowing 96h increases net to +19.35R. Do not change timeout silently.
- **Costs**: **0.075% effective taker each side** (0.1% × BNB 25% discount; if not paying in BNB, use 0.1%) + 10 USD stop slippage; funding/margin interest not modeled; actual Binance OCO/slippage not yet canaried. Research fee formula is the simple round-trip approximation `2 × fee × entry` (not dual-notional; difference small).
- **Direction**: both sides; long only 4 trades, so long-side evidence is thin; short side positive in this sample.
- **Execution**: current `macro_pullback` is a new strategy id; release added but **not bound**; live binding unchanged (user wants current strategy kept until BTC and XAUT new candidates are ready).

## 6. Decision & next steps

1. **Candidate accepted for research/paper**: `macro_pullback_btc_v1`.
2. **Do not live-bind yet**: wait until XAUT has its own 15m candidate and both pass forward/paper; then switch BTC/XAUT bindings together (then add other symbols).
3. Re-run this report on a fresh 15m forward slice; require positive net R after fee, one-position accepted, and similar DD before replacing.
4. Keep current BTC binding (`ema_adx_band_btc_v1`) for now; live remains stopped.

## 7. Reproduce

```bash
# research audit (no timeout; integrity/funnel; all observations 360d)
python3 scripts/step4_strategy_audit.py --root data_15m \
  --base research/step4/base/strategy_decision.macro_pullback_btc_v1.yaml \
  --variants research/step4/configs/macro_pullback_btc_candidates.yaml \
  --variant-id macro_pullback_btc_v1 --symbols BTCUSDT --split full \
  --out /tmp/macro_pullback_full.md --json-out /tmp/macro_pullback_full.json

# dev / val
... --split dev --out /tmp/macro_pullback_dev.md
... --split val --out /tmp/macro_pullback_val.md
```

Files:
- strategy: `src/pipeline/strategy_decision/macro_pullback.py`
- release: `config/strategies/macro_pullback_btc_v1.yaml`
- research flat: `research/step4/base/strategy_decision.macro_pullback_btc_v1.yaml`
- variants: `research/step4/configs/macro_pullback_btc_candidates.yaml`
- tests: 214 passed (new `test_macro_pullback_long_short_and_filters`).


## 8. Next research: support/resistance exits (not yet tested)

The current candidate deliberately uses fixed `3×ATR` SL / `4R` TP; this isolates the entry edge and matches the existing fixed-OCO execution/audit baseline. It is **not** a claim that fixed levels are optimal. A separate branch can test, on the same `macro_pullback` entries:

- fixed ATR SL + TP at nearest overhead resistance / below support (use `levels.*`, `vp.vah/val/poc`, prior-day high/low, swing points; level known at signal bar; buffer; skip/fallback if net RR too low);
- structural SL (beyond swing/level + buffer) with fixed 4R;
- both structural SL and TP; compare win/netR/avgR/PF/DD/fee and timeout mix.

Keep the saved `macro_pullback_btc_v1` baseline unchanged; evaluate any SR variant on dev then val, avoid tuning on val, and require forward confirmation before replacing. With only 11 accepted trades, SR exits can easily overfit the same trades.

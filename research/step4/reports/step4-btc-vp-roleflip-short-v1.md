# BTCUSDT — VP Role-Flip Short v1（research candidate）

- Date: 2026-12-20 (NZ)
- Data: `data_15m/BTCUSDT/observation` (15m grid; `15m_1h_m15`; 360d, 34,564 obs)
- Semantics: one-position / busy; **market next 15m open**; fixed SL/TP; 48h audit timeout; fee **0.075%/side** (BNB discount, `config/execution.yaml`); BTC stop slippage buffer 10 USD; no partial/trailing; no 5m.
- Status: **research candidate only — NOT live-bound**; live binding unchanged; no orders.
- Config: `research/step4/configs/vp_roleflip_short_v1.yaml` (base: `main_vp_flip_retest_va84_trend_short_cvd_vol_flags.yaml`).

## 1. Idea

VP gives the level; EMA/macro regime gives the side; 15m acceptance + retest gives timing. In a 1h bear regime, a **1h VAL breakdown** that is accepted and retested from below is treated as a **role flip** (old support → resistance), i.e. continuation short.

1h structure: macro VP from 1h × 336 bars (profile-derived, not hardcoded), VA 84%; only **VAL** used as the role-flip level for shorts. (Long VAH breakouts were tested separately and failed; see §5.)

## 2. Rules

| step | rule |
|---|---|
| 1h regime | short-only; `macro_trend_down` (1h regime flag). Long side disabled by design after separate tests |
| break | 15m close < VAL − 0.25 × macro ATR |
| wait | up to 8 hours for retest |
| retest / acceptance | 15m high ≥ VAL − 0.25×ATR (band) and close < VAL |
| aux confirmations at retest | `micro.volume.cvd.state != "bull"` (not opposing) and `micro.volume.volume.ratio_vs_ma ≥ 1.0` |
| entry | market at next 15m open |
| SL | **VAL + 0.25×ATR (band) + 1.0×ATR (buffer) = VAL + 1.25×ATR** |
| TP | **2R** from actual entry risk (fixed R) |
| timeout | 48h audit timeout |
| one-position | busy signals skipped; no overlap |
| fee | 0.075%/side effective (0.1% × BNB 25% discount); simple `2×fee×entry` R normalization |
| no | 5m, partial, trailing, add, reverse, live |

## 3. Results (headline)

| period | n | net R | gross R | fee R | avg R | win | PF | maxDD R | TP / SL / timeout |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| dev (<2026-10-16) | 31 | **+10.205** | +15.205 | 5.000 | +0.329 | 51.6% | 1.61 | −10.02 | 15 / 14 / 2 |
| val (>=2026-10-16) | 11 | **+3.977** | +5.250 | 1.273 | +0.362 | 54.5% | 1.72 | −3.01 | 5 / 5 / 1 |
| **full 360d** | **42** | **+14.182** | **+20.455** | **6.273** | **+0.338** | **52.4%** | **1.64** | **−10.02** | 20 / 19 / 3 |

- avg hold ≈ 48.2 bars (~12h); enter signals = 66; busy skipped = 24; no pending fill (market); 0 open_end in this run.
- **gross > fee** in full/dev/val; both dev and val positive. This is the first VP-primary research candidate to clear that bar (at 0.075%/side).
- At the old 0.1%/side fee: fee R would be ~8.36, net ≈ +12.09R (still positive).

### Monthly full net (research stability)

```text
2026-01 +2.79  2026-02 +4.58  2026-03 +2.52  2026-04 -1.12
2026-05 +3.58  2026-06 +1.47  2026-07 -1.16  2026-08 -1.98
2026-09 -4.67  2026-10 +8.38  2026-11 -3.01  2026-12 +2.81
```

7/12 positive months; worst month Sep −4.67R; Oct +8.38R. Not smooth, but no single-month wipeout of the full result.

## 4. Variants / ablations (full 360d, fee 0.075%)

| variant | n | net R | gross R | fee R | avg R | win | PF | maxDD | dev / val |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **v1: flags + CVD + vol + 2R** | 42 | **+14.18** | +20.46 | 6.27 | +0.338 | 52.4% | 1.64 | −10.02 | +10.21 / +3.98 |
| ema_stack trend + CVD + vol + 2R | 41 | +13.88 | +20.08 | 6.20 | +0.339 | 51.2% | 1.62 | −10.02 | +10.21 / +3.68 |
| flags + CVD + vol + 3R | 39 | +14.73 | +20.44 | 5.71 | +0.378 | 43.6% | 1.60 | −11.14 | +11.45 / +3.27 |
| CVD + vol only, 2R | 41 | +13.88 | +20.08 | 6.20 | +0.339 | 51.2% | 1.62 | −10.02 | +10.21 / +3.68 |
| CVD only (no vol) | 47 | +12.84 | +20.04 | 7.20 | +0.273 | 48.9% | 1.48 | −11.30 | +6.72 / +6.12 |
| volume only (no CVD) | 52 | +13.63 | +22.58 | 8.95 | +0.262 | 50.0% | 1.45 | −12.28 | +4.55 / +9.08 |
| no CVD/vol filters (short only) | 58 | +12.64 | +22.51 | 9.86 | +0.218 | 48.3% | 1.36 | −12.85 | +3.04 / +9.61 |
| flags + CVD + vol + 2R, buffer 0.75 | 42 | +7.66 | +15.63 | 7.97 | +0.182 | 47.6% | 1.30 | −12.40 | +4.20 / +3.46 |
| flags + CVD + vol + 2R, buffer 1.25 | 53 | +7.64 | +15.55 | 7.91 | +0.144 | 45.3% | 1.24 | −12.84 | −3.33 / +10.97 |
| flags + CVD + vol + 2R, macro strong only | 25 | −0.07 | +3.65 | 3.72 | −0.003 | 40.0% | 1.00 | −8.06 | −2.24 / +2.17 |

Key ablation findings:

- **CVD + volume together** add to avg/PF and reduce DD vs no filters; CVD alone improves dev at cost of val; volume alone improves val; combined balances.
- **Buffer 1.0 ATR** is the sweet spot in this sample; 0.75 and 1.25 both worse (feeR increases or win drops).
- **3R** raises net/avg but lowers win and val; 2R is the primary; 3R is a near-equivalent variant.
- `macro_trend_strong` filter over-filters (n25, net flat); not used.

## 4b. Statistical / robustness probes

- Bootstrap (20k resamples of 42 trade R): mean +0.338R, 95% CI **−0.092 to +0.769**, P(mean ≤ 0) ≈ **0.065**. Marginal, not a strong statistical proof.
- Quarterly net: Q1 +9.88R (12), Q2 +3.92R (8), **Q3 −7.80R (7)**, Q4 +8.18R (15). 7/12 months positive; Q3 is the weak quarter.
- Fee sensitivity: at old 0.1%/side, gross +20.46, fee ~8.36, net **+12.09R** (still positive).
- More probes (all worse than v1):
  - limit at VAL (instead of market): n30, net +3.01R;
  - require micro EMA55/200 alignment: n38, net +11.57R;
  - VA 86%: n44, net +9.45R.
- These probes were not adopted; v1 stays config above.

## 5. What failed / limits (must read)

- **Long side fails**. For the same role-flip setup in 1h bullish stack: full long-only (no CVD/vol) n42 net −10.59R; with CVD+vol n35 net −11.07R. The 1h VAH breakout + retest long did not work on this BTC sample. Do **not** force symmetry; v1 is intentionally **short-only**.
- **Range fade / context-rejection branch**:
  - 1h POC/HVN/LVN/swing band + 15m rejection + RANGE/trend pullback: full n70 net −4.58R (gross +2.23, fee 6.81); dev −1.50, val −3.08.
  - Joint range-fade + trend-continuation: full n154 net −8.95R; dev −15.33, val +6.39. Range fade dragged it down; not included in v1.
- **XAUTUSDT fails**: same v1 config on XAUT full n23 net −2.61R (dev −6.36, val +3.75). This is a **BTC-only** candidate; XAUT needs its own research.
- **Short-only / regime-specific**: v1 trades only when `macro_trend_down`; if BTC enters sustained bull regime it will HOLD. That is a deliberate conditional strategy, not a universal VP rule.
- **Selection risk**: many VP variants were explored; dev/val are temporal checks, not pristine holdout; val n=11 is small. Need forward/paper confirmation before any live change.
- **No 5m / no partial/trailing**: all research is 15m + fixed 2R; no management experiments yet.
- B0 comparison: B0 full +14.67R, n11, avg +1.33R, PF 4.99, DD −2.43R; v1 full +14.18R, n42, avg +0.34R, PF 1.64, DD −10.02R. **B0 remains risk-adjusted leader; v1 is a distinct VP-primary candidate with more trades/lower per-trade quality.** Do not replace binding without forward validation.

## 6. Decision

- **Accept as research candidate `vp_roleflip_short_v1`** for paper replay / forward watch; **not live-bound**.
- Next: paper replay + forward slice on BTC; check that short-only regime persists; test XAUT separately; consider partial/trailing only after forward confirms gross edge.
- B0 / current live binding unchanged; no orders.

## 7. Reproduce

```bash
python3 scripts/research_audit.py --symbol BTCUSDT \
  --config research/step4/configs/vp_roleflip_short_v1.yaml \
  --sequence-strategy research/step4/strategies/main_vp.py:main_vp \
  --timeout-hours 48 --split all \
  --out /tmp/vp-roleflip-short-v1.md \
  --json-out /tmp/vp-roleflip-short-v1.json \
  --csv-out /tmp/vp-roleflip-short-v1.csv
```

Artifacts: `reports/step4-btc-vp-roleflip-short-v1.json`; other ablations `reports/main-vp-short-*.json`; full research log `docs/notes/main-vp-research.md`.

# BTCUSDT — VP Role-Flip Short 4R（research candidate）

- Date: 2026-12-20 (NZ)
- Data: `data_15m/BTCUSDT/observation` (15m grid; `15m_1h_m15`; 360d, 34,564 obs)
- Semantics: one-position/busy; **market next 15m open**; fixed SL/TP; **TP=4R**; 48h audit timeout; fee **0.075%/side** (BNB 25% discount; `config/execution.yaml`); BTC stop slippage buffer 10 USD; no partial/trailing; no 5m.
- Status: **research candidate only — NOT live-bound**; live binding unchanged; no orders.
- Config: `research/step4/configs/vp_roleflip_short_4r.yaml` (same setup as v1 RR2, target changed 2R→4R; **4R is the current best candidate**).

## 1. Rules

| step | rule |
|---|---|
| 1h regime | **short-only**; `macro_trend_down` (1h regime flag). 1h macro EMA bear stack is an equivalent robustness variant; long side failed separately |
| 1h VP terrain | macro VP from **profile macro bars** (1h × 336 current profile; not hardcoded), VA **84%**; role-flip level = **VAL** |
| break | 15m close < VAL − 0.25 × macro ATR |
| wait | up to 8 hours for retest |
| retest/acceptance | 15m high ≥ VAL − 0.25×ATR (band), close < VAL |
| aux confirmations at retest | `micro.volume.cvd.state != "bull"`; `micro.volume.volume.ratio_vs_ma ≥ 1.0` |
| entry | market at next 15m open |
| SL | **VAL + 0.25×ATR band + 1.0×ATR buffer = VAL + 1.25×ATR** |
| TP | **4R** from actual entry risk (fixed R) |
| timeout | 48h audit timeout |
| one-position | busy signals skipped; no overlap |
| fee | 0.075%/side effective (BNB discount); simple `2×fee×entry` R normalization |
| no | 5m, partial, trailing, add, reverse, live |

## 2. Results (headline)

| period | n | net R | gross R | fee R | avg R | win | PF | maxDD R | TP / SL / timeout |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| dev (<2026-10-16) | 29 | **+22.283** | +26.985 | 4.702 | +0.768 | 41.4% | 2.16 | −10.02 | 11 / 16 / 2 |
| val (>=2026-10-16) | 10 | **+5.258** | +6.267 | 1.009 | +0.526 | 50.0% | 1.95 | −3.01 | 2 / 5 / 3 |
| **full 360d** | **39** | **+27.542** | **+33.252** | **5.711** | **+0.706** | **43.6%** | **2.12** | **−10.16** | 13 / 21 / 5 |

- avg hold ≈ 74 bars (~18.5h); enter=66, busy=27; no pending fill (market); 0 open_end.
- **gross > fee**; dev +22.28 / val +5.26 / full +27.54 — all positive.
- At old 0.1%/side fee: gross +33.25, fee ~7.61, net ≈ **+25.64R** (still positive).
- Bootstrap (20k resamples of 39 trades): mean **+0.706R**, 95% CI **+0.010 to +1.424**, P(mean≤0) ≈ **0.023** — first candidate with bootstrap CI above 0, though lower bound is thin.
- Monthly: 7/12 positive. Q1 +16.91 (11), Q2 +11.79 (8), **Q3 −7.80 (7)**, Q4 +6.64 (13). Q3 remains the weak quarter; Oct/Dec recovered.

## 3. Variants / ablations

| variant | n | net R | gross R | fee R | avg R | win | PF | maxDD | dev / val |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **4R, flags, CVD+vol** | 39 | **+27.54** | +33.25 | 5.71 | +0.706 | 43.6% | 2.12 | −10.16 | +22.28 / +5.26 |
| 4R, EMA stack, CVD+vol | 38 | +27.24 | +32.91 | 5.67 | +0.717 | 44.7% | 2.10 | −10.46 | +22.28 / +4.96 |
| 3R, flags, CVD+vol | 39 | +14.73 | +20.44 | 5.71 | +0.378 | 43.6% | 1.60 | −11.14 | +11.45 / +3.27 |
| 2R, flags, CVD+vol (v1) | 42 | +14.18 | +20.46 | 6.27 | +0.338 | 52.4% | 1.64 | −10.02 | +10.21 / +3.98 |
| 5R, flags, CVD+vol | 38 | +14.33 | +22.78 | 8.45? | +0.377 | — | 1.51 | −15.08 | +7.08 / +7.24 |
| 4R, no CVD/vol (short-only) | — | — | — | — | — | — | — | — | not re-run; 2R ablation +12.64 vs +14.18 |

Key: **4R is the sweet spot in this sample; 5R falls back** (more timeouts / fewer TPs). The 4R result is robust to `flags` vs `ema_stack` trend filter (+27.54 vs +27.24).

## 4. Limits / caveats (must read)

- **Short-only BTC, bear-regime specific**. Long side (1h bull stack + VAH breakout/retest) failed: full long-only n42 net −10.59R; with CVD+vol n35 net −11.07R. Do not force symmetry.
- **XAUT fails**: same 4R config on XAUT full n22 net **−5.51R** (dev −10.16, val +4.65). BTC-only candidate. XAUT side probes: long-only n10 **−8.11R**, both n32 **−13.61R**; earlier 2R XAUT short −11.97 / both −30.96 / long −18.99. No XAUT version of this role-flip setup works.
- **Range fade / joint selector failed**: 1h POC/HVN/LVN/swing rejection full n70 net −4.58R; joint range-fade + trend-continuation n154 net −8.95R. Role-flip short only is the surviving branch.
- **Selection risk**: many variants were scanned; dev/val are temporal checks, not pristine holdout; val n10; Q3 −7.8R; 4R chosen after seeing 3R/5R; bootstrap lower bound +0.01 is marginal.
- **No 5m, no partial/trailing, no add/reverse**; TP is fixed 4R.
- **B0 comparison**: B0 full +14.67R, n11, avg +1.33, PF 4.99, DD −2.43; VP 4R full +27.54R, n39, avg +0.71, PF 2.12, DD −10.16. VP has larger net/more trades but lower per-trade quality/PF and deeper DD; B0 remains lower-DD leader. **Do not replace B0/live without paper/forward.**
- **Not live-bound**; no orders.

## 4b. Side scope probes (4R, same config)

| scope | n | net R | dev | val | PF | DD | note |
|---|---:|---:|---:|---:|---:|---:|---|
| **short only (candidate)** | 39 | **+27.54** | +22.28 | +5.26 | 2.12 | −10.16 | chosen |
| both sides | 75 | +18.26 | +15.49 | +2.78 | 1.32 | −15.81 | long side drags |
| long only | 36 | **−9.28** | −6.79 | −2.48 | 0.71 | −17.93 | fails |

XAUT same 4R short-only: n22 net −5.51R (dev −10.16, val +4.65). Therefore candidate is **BTC-only, short-only**; do not run both sides/XAUT with this config.

## 5. Decision

- **Current best VP-primary research candidate: VP Role-Flip Short 4R** (BTC short-only, 1h bear regime, macro VP VAL role-flip + 15m retest + CVD/volume; 4R target).
- Next: paper replay + forward slice; verify Q3-like chop doesn't repeat; XAUT needs separate research; still no live binding.
- B0/live unchanged.

## 6. Reproduce

```bash
python3 scripts/research_audit.py --symbol BTCUSDT \
  --config research/step4/configs/vp_roleflip_short_4r.yaml \
  --sequence-strategy research/step4/strategies/main_vp.py:main_vp \
  --timeout-hours 48 --split all \
  --out /tmp/vp-roleflip-short-4r.md \
  --json-out /tmp/vp-roleflip-short-4r.json \
  --csv-out /tmp/vp-roleflip-short-4r.csv
```

Artifacts: `reports/step4-btc-vp-roleflip-short-4r.json`; ablations `reports/main-vp-short-4r-ema.json`, `main-vp-short-5r.json`, `main-vp-short-4r-xaut.json`.

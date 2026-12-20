# XAUTUSDT — VP-Conditioned EMA POC Union Short（current best XAUT research candidate）

- Date: 2026-12-20 (NZ)
- Data: `data_15m/XAUTUSDT/observation` — 24,332 obs; 2026-04-09 → 2026-12-19 (~254d; −23.1% down period)
- Semantics: one-position/busy; **market next 15m open**; fixed SL/TP; 48h timeout; fee **0.075%/side** (BNB discount); XAUT stop slippage buffer 1.0 USD; no 5m; no partial/trailing.
- Status: **XAUT research candidate only — NOT live-bound**; existing XAUT binding unchanged; no orders.
- Config: `research/step4/configs/xaut_vp_ema_union_poc_short.yaml` (supersedes `xaut_vp_ema_poc_short.yaml` n23 version).

## 1. Rules

Base = existing XAUT macro-EMA candidate (15m), short-only:
- 1h macro EMA 8/21 death cross, age ≤ 1; macro close < EMA55; macro ADX ≤ 28; exclude extreme/squeeze.
- **SL = 2×macro ATR; TP = 3R**; 48h timeout; one-position; market next open.

VP / CVD structure filters:
- macro VP: 1h VP (VA 84%, profile-derived macro bars; 336×1h current profile), **POC**.
- trade only if **price ≥ POC − 0.25×ATR** **OR** **micro CVD state == bull**.
  - Rationale: (a) don't short already far below fair value; (b) in this gold downtrend, a bullish-flow short (selling into buying/absorption) was also positive in the baseline sample.
- **micro volume ratio_vs_ma < 1.0** (avoid high-volume chase).
- No CVD exclusion; no 5m; no partial/trailing.

## 2. Results (fee 0.075%/side)

| period | n | net R | gross R | fee R | avg R | win | PF | maxDD | TP/SL/TO |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| dev (<2026-10-16) | 26 | **+9.484** | +21.459 | 11.975 | +0.365 | 53.8% | 1.49 | −7.63 | 8/11/7 |
| val (>=2026-10-16) | 9 | **+10.683** | +12.935 | 2.252 | +1.187 | 77.8% | 4.49 | −1.86 | 5/2/2 |
| **full 254d** | **35** | **+20.167** | **+34.394** | **14.227** | **+0.576** | **60.0%** | **1.90** | **−7.63** | 13/13/9 |

- gross > fee; dev/val/full all positive.
- At old 0.1%/side fee: gross 34.39, fee ~18.97, net ≈ **+15.42R** — still positive.
- Bootstrap 95% CI on mean R: **−0.109 to +1.241**, P(mean≤0) ≈ **0.047** — marginal; n35.
- Monthly (8 observed): Apr +8.52, May +2.61, Jul −1.83, Aug +1.46, Sep +4.37, Oct −2.09, Nov +7.06, Dec +0.07 → **6/8 positive**.
- Enter 92; busy 56; n35; market fills; 0 open_end. avg hold ~? (JSON has avg_hold_bars); TP/SL/TO 13/13/9.

## 3. Variants

| variant | n | net R | gross | fee | avg | win | PF | DD | dev / val |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **union + vol<1, tol 0.25 (v2)** | 35 | **+20.17** | 34.39 | 14.23 | +0.576 | 60.0% | 1.90 | −7.63 | +9.48 / +10.68 |
| union + vol<1, tol 0.0 | 33 | +19.50 | 33.14 | 13.64 | +0.591 | 60.6% | 1.92 | −6.43 | +8.82 / +10.68 |
| union + vol<1, tol 0.25, max_adx 30 | 38 | +20.38 | 35.25 | 14.87 | +0.536 | 57.9% | 1.83 | −7.63 | +10.85 / +9.53 |
| union no volume cap, tol 0.25 | 42 | +13.23 | 27.55 | 14.33 | +0.315 | 47.6% | 1.46 | −5.78 | +5.44 / +7.79 |
| previous v1: POC-above + CVD not bull, tol 0.25 | 23 | +16.23 | 24.48 | 8.25 | +0.706 | 60.9% | 2.29 | −4.63 | +10.06 / +6.18 |
| EMA baseline 3ATR/3R, no VP | 60 | +13.12 | — | — | +0.219 | — | 1.35 | −10.13 | +4.41 / +8.71 |
| EMA baseline 2ATR/3R, no VP | 64 | +12.75 | 37.55 | 24.80 | +0.199 | 48% | 1.27 | −7.44 | +5.78 / +6.97 |

- Union rule boosts sample vs v1 (35 vs 23), net +20.17 vs +16.23, val +10.68 vs +6.18; DD deeper (−7.63 vs −4.63) and PF lower.
- max_adx 30 variant: n38 +20.38, dev +10.85 / val +9.53, PF1.83, DD−7.63; monthly 5/8, bootstrap p≈0.051. Almost same as n35 candidate; n35 (max_adx 28) retained for higher PF/monthly consistency; ADX30 is a sample-robustness variant, not a new candidate.
- Volume cap < 1.0 is important: without it union n42 net +13.23.
- Strict POC-above + CVD not bull v1 remains a lower-DD variant.

## 4. Limits / caveats (must read)

- **n=35, val=9** — still small; 254d only. val 77.8% win / PF 4.49 should not be over-read.
- **Short-only + 254d down period** (−23%): directional selection risk; gold bull regime untested.
- **Hybrid, not pure VP**: EMA baseline supplies direction/timing; VP POC/CVD/volume supply structure filter. Pure XAUT VP branches all failed.
- **Selection risk**: union/CVD/volume filters were found by inspecting baseline trade features; needs forward/paper validation; no pristine holdout.
- **n35 with bootstrap CI lower bound −0.109** (p≈0.047): marginal.
- Existing XAUT live binding/candidate unchanged; **not live-bound**; no orders; no 5m; no partial/trailing.
- XAUT current baseline 15m EMA 2ATR/3R n64 +12.75; union+vol n35 +20.17 with better avg/PF but deeper DD.

## 5. Reproduce

```bash
python3 scripts/research_audit.py --symbol XAUTUSDT \
  --config research/step4/configs/xaut_vp_ema_union_poc_short.yaml \
  --sequence-strategy research/step4/strategies/main_vp.py:main_vp \
  --timeout-hours 48 --split all \
  --out /tmp/xaut-vp-ema-union-poc-short.md \
  --json-out /tmp/xaut-vp-ema-union-poc-short.json
```

Artifacts: `reports/step4-xaut-vp-ema-union-poc-short.json`; variants `reports/main-vp-xaut-union-*.json`.

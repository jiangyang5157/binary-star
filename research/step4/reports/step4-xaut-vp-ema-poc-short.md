# XAUTUSDT — VP-conditioned EMA POC Short（research candidate）

- Date: 2026-12-20 (NZ)
- Data: `data_15m/XAUTUSDT/observation` — 24,332 obs; 2026-04-09 → 2026-12-19 (~254d; −23.1% down period)
- Semantics: one-position/busy; **market next 15m open**; fixed SL/TP; 48h timeout; fee **0.075%/side** (BNB discount; `config/execution.yaml`); XAUT stop slippage buffer 1.0 USD; no 5m; no partial/trailing.
- Status: **XAUT research candidate only — NOT live-bound**; existing XAUT candidate/live binding unchanged; no orders.
- Config: `research/step4/configs/xaut_vp_ema_poc_short.yaml`.

## 1. Why hybrid

Pure XAUT VP branches were tested first and failed:

| XAUT pure VP branch | n | full net R |
|---|---:|---:|
| role-flip short 4R | 22 | **−5.51** |
| role-flip long 4R | 10 | −8.11 |
| role-flip both 4R | 32 | −13.61 |
| context rejection (POC/HVN/LVN/swing) | 69 | **−37.93** |
| macro VA edge fade | 39 | **−25.74** |
| anchor trend | 286 | **−238.60** |
| VAH rejection short (best variant) | 23 | +1.00 |
| XAUT event-study leads: VAL break short in 1h UP / VAH break long in 1h DOWN | 6 / 7 | −4.85 / +2.26 |

XAUT event study did show some conditional forward-return structure (VAH rejection in 1h UP/RANGE; VAL break in 1h UP), but no pure VP entry/SL/TP combination survived costs with adequate sample.

The survivor is **VP as a structure filter on the existing XAUT EMA candidate**:
- EMA: existing `ema_macro_trend_xaut_v1` direction/timing — macro 1h EMA 8/21 death cross (age ≤ 1), macro close < EMA55, macro ADX ≤ 28, exclude extreme/squeeze; short-only.
- **VP primary filter**: 1h macro VP (VA 84%, profile-derived macro bars, 336×1h current profile): require **price ≥ POC − 0.25×ATR** at signal (`poc_tol_atr: 0.25`; do not short when price is already far below fair value). Note: price is typically 3–4 ATR above the 14d POC in this downtrend; POC = 1h value reference.
- **Aux filter**: micro CVD state ∈ {bear, neutral} (exclude bull at entry). No volume filter.
- Entry market next open; **SL = 2×macro ATR; TP = 3R**; 48h; one-position.
- Base EMA with 2ATR/3R (no VP filter): n64, full +12.75R, avg +0.199, PF1.27, DD −7.44. Filtering above POC + CVD leaves n21 but raises avg/PF/DD sharply.

## 2. Results (fee 0.075%/side)

| period | n | net R | gross R | fee R | avg R | win | PF | maxDD | TP/SL/TO |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| dev (<2026-10-16) | 20 | **+10.059** | +17.797 | 7.738 | +0.503 | 55.0% | 1.80 | −4.63 | 6/8/6 |
| val (>=2026-10-16) | 3 | **+6.175** | +6.685 | 0.510 | +2.058 | 100% | — | 0.00 | 2/0/1 |
| **full 254d** | **23** | **+16.234** | **+24.482** | **8.248** | **+0.706** | **60.9%** | **2.29** | **−4.63** | 8/8/7 |

- gross > fee; dev/val/full all positive.
- At old 0.1%/side fee: gross 24.48, fee ~11.00, net ≈ **+13.48R** — still positive.
- Bootstrap 95% CI on mean R: **−0.074 to +1.454**, P(mean≤0) ≈ **0.038** — lower bound crosses 0 because n=23; not strong proof.
- Monthly (7 observed months): Apr +4.65, May +5.02, Jul −1.97, Aug +1.65, Sep +1.94, Oct −1.23, Nov +6.17 → **5/7 positive**; Q2 +? / Q3 +? / Q4 +?; all quarters positive in strict variant; exact tol .25 monthly above.
- avg hold ≈ ~100 bars (~25h); TP/SL/TO = 8/8/7; enter=86, busy=63; market fills; 0 open_end.
- `poc_tol_atr: 0.25` (allow price up to 0.25 ATR below POC); strict `0.0` variant: n21 **+15.731R** (avg .749, PF2.38, DD−4.63), dev +9.556, val +6.175.

## 3. Variants

| variant | n | net R | avg | PF | DD | dev / val |
|---|---:|---:|---:|---:|---:|---|
| **VP POC-above + CVD not bull (v1, tol 0.25)** | 23 | **+16.23** | +0.706 | 2.29 | −4.63 | +10.06 / +6.18 |
| strict POC-above (tol 0.0) + CVD | 21 | +15.73 | +0.749 | 2.38 | −4.63 | +9.56 / +6.18 |
| POC-above, no CVD filter | 22 | +14.66 | +0.667 | 2.15 | −5.90 | +8.49 / +6.18 |
| POC tolerance 0.5 ATR + CVD filter | 24 | +14.94 | +0.622 | 2.07 | −5.65 | +8.77 / +6.18 |
| EMA baseline 2ATR/3R, no VP filter | 64 | +12.75 | +0.199 | 1.27 | −7.44 | +5.78 / +6.97 |
| EMA baseline 3ATR/3R, no VP filter | 60 | +13.12 | +0.219 | 1.35 | −10.13 | +4.41 / +8.71 |
| EMA baseline 2ATR/2R, no VP filter | 60 | +7.42 | +0.124 | 1.19 | −7.17 | +2.49 / +4.92 |

VP POC filter improves avg/PF/DD; CVD filter adds a little; tolerance 0.5 gives n24 with slightly lower avg. v1 (strict POC + CVD) is best on avg/PF/DD.

## 4. Caveats (must read)

- **n=23, val=3** — very small; val 100% win is not evidence of robustness. XAUT has only 254d of history.
- **Short-only + downtrend sample** (XAUT −23%): directional selection risk; if gold regime changes, likely fails.
- **Hybrid, not pure VP**: EMA supplies direction/timing; VP supplies POC structure filter + CVD confirmation. Pure VP XAUT branches failed. If the requirement is strictly "VP-only entry", this is not that.
- **VP filter may be period-specific**: 1h POC is far below price in this downtrend; the filter is effectively "don't short already-extended below value". Needs forward confirmation.
- **Existing XAUT candidate/binding not changed**; old XAUT 30m candidate +13.9R n55 is a separate historical baseline; current 15m EMA baseline +13.12R n60 (3ATR/3R). v1 gives higher net/avg/PF/DD but fewer trades; **research candidate only**, not live.
- No 5m; no partial/trailing; no add/reverse.
- n21 / val3 is not enough to claim "satisfactory live strategy"; treat as **XAUT research candidate v1** pending paper/forward.

## 5. Reproduce

```bash
python3 scripts/research_audit.py --symbol XAUTUSDT \
  --config research/step4/configs/xaut_vp_ema_poc_short.yaml \
  --sequence-strategy research/step4/strategies/main_vp.py:main_vp \
  --timeout-hours 48 --split all \
  --out /tmp/xaut-vp-ema-poc-short.md \
  --json-out /tmp/xaut-vp-ema-poc-short.json
```

Artifacts: `reports/step4-xaut-vp-ema-poc-short.json`; variants `reports/main-vp-xaut-ema-poc*.json`.

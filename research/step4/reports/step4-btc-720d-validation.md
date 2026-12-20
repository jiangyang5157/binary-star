# BTCUSDT — 720d 15m validation of VP Role-Flip Short 4R and B0

- Date: 2026-12-20 (NZ)
- Data root: **`data_15m_720d/`** (separate research root; canonical `data_15m/` untouched)
- Raw: BTCUSDT history 15m/1h, 2024-12-13 → 2026-12-19 (~735d)
- Observations: **69,316** 15m observations, 2024-12-27 → 2026-12-19 (early period built; existing 360d observations copied/reused)
- Semantics: one-position/busy; market next 15m open; fixed SL/TP; 48h timeout; fee 0.075%/side (BNB); BTC stop slippage buffer 10 USD; no 5m; no partial/trailing.

## Windows

| window | ts range | role |
|---|---|---|
| **early OOS** | 2024-12-27 → 2025-12-24 | new data, NOT used for selecting either strategy |
| **current 360d** | 2025-12-24 → 2026-12-19 | already used for candidate selection |
| **full 720d** | 2024-12-27 → 2026-12-19 | combined |

## VP Role-Flip Short 4R

| window | n | net R | gross R | fee R | avg R | win | PF | maxDD | TP/SL/TO |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| early OOS | 36 | **−3.103** | +1.302 | 4.405 | −0.086 | 27.8% | 0.89 | −10.74 | 6/25/5 |
| current 360d | 39 | **+27.542** | +33.252 | 5.711 | +0.706 | 43.6% | 2.12 | −10.16 | 13/21/5 |
| full 720d | 75 | +24.439 | +34.555 | 10.116 | +0.326 | 36.0% | 1.46 | −10.74 | 19/46/10 |

**Verdict: VP 4R fails the earlier OOS.** Early 360d is net negative (gross +1.30 barely above zero, fee 4.41 kills it; win 27.8%). The positive 720d full result (+24.44R) comes entirely from the current 360d (+27.54R); early is −3.10R. Therefore the VP 4R edge is **period/regime specific**, not a 720d-robust strategy. Do not live-bind.

## B0 `macro_pullback_btc_v1`

| window | n | net R | gross R | fee R | avg R | win | PF | maxDD | TP/SL/TO |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| early OOS | 14 | **+4.043** | +6.768 | 2.725 | +0.289 | 28.6% | 1.37 | −6.24 | 4/9/1 |
| current 360d | 11 | **+14.668** | +17.002 | 2.334 | +1.333 | 72.7% | 4.99 | −2.43 | 4/3/4 |
| full 720d | 25 | **+18.711** | +23.770 | 5.059 | +0.748 | 48.0% | 2.27 | −6.24 | 8/12/5 |

**Verdict: B0 passes earlier OOS** (n14 +4.043R, PF1.37, DD−6.24) though early win rate is low (28.6%) and PF thin; current 360d is very strong. B0 remains the more robust BTC research candidate.

## What this establishes

- The 720d test was **worth doing**: it exposes that the BTC VP 4R candidate was period-specific (2025–2026), not robust across the earlier period.
- B0 survives the earlier period; its edge is more consistent (though early sample n14).
- **Do not tune VP on the 720d early window** after seeing this; that would be data snooping. If VP continues, it needs a new hypothesis/regime model, not parameter fitting.
- No live binding/orders; existing B0/live unchanged.
- XAUT is separate (254d only; no 720d).

## Artifacts / reproduce

- 720d root: `data_15m_720d/` (4.4GB; local, gitignored; raw history symlinked; canonical `data_15m/` untouched)
- Reports: `reports/step4-btc-720d-vp4r.json`, `reports/step4-btc-720d-b0.json`
- Command:
  ```bash
  python3 scripts/research_audit.py --root data_15m_720d --symbol BTCUSDT \
    --config research/step4/configs/vp_roleflip_short_4r.yaml \
    --sequence-strategy research/step4/strategies/main_vp.py:main_vp \
    --timeout-hours 48 --split all --out /tmp/btc_vp4r_720d.md --json-out /tmp/btc_vp4r_720d.json
  ```

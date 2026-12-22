# Step17 — BTC high-frequency R&D attempt (target per-strategy average 3–4 days/order)

**Status: first high-frequency attempt; no Gate PASS; no live changes.**

## Target

User wants a fresh BTC long+short strategy with **per-strategy average ~3–4 calendar days per order** (average, not a hard max-gap), same fresh-EMA rules: EMA21/55 default, EMA8 optional, EMA200 excluded, other variables open-minded.

720d target n (closed trades, no-timeout):
- 3d/order: `n >= 720/3 = 240`
- 4d/order: `n >= 720/4 = 180`
- current low-freq live BTC: n36/36 over 722.9d ≈ 20d/order.

## Data / features

Reused existing BTC 720d research features: `research/step5/data/btc_720d_features.pkl` (69,398 rows; `lab.load()` adds next-open e_open). No changes to existing live/features. All scans use `research/step5/lab.py` (fee 0.075%/side, BTC slip 10 USD, one-position, no-timeout for these scans; Gate exact is authoritative).

## Scans

- `scan_hf.py`: 1,600 configs; lower-threshold breakout (lookback 8/16/24/48, ATR 0/20/40, vol 0/1.2, session all/weekday/London/NY overlap/Asia, no-trend/21-55/8-21-55), VWAP 24h distance reversion, EMA21 distance reversion. `scan_hf.csv`.
  - **NOTE: side split columns in `scan_hf.csv` come from the combined one-position simulation, NOT standalone side PnL; do not use them as standalone side evidence.**
  - VWAP reversion and EMA21 distance reversion were strongly negative after costs (all n>=180 top negative).
- `scan_side.py`: 1,669 standalone long/short configs (BRK/PDVA/EMA-cross; no combined confounding). `scan_side.csv`.
- `scan_side2.py`: shorter-lookback (8/12/16/24) standalone breakout; `scan_side2.csv`.
- `scan_stops.py`: larger TP multiples (3/5, 4/6, 5/8) for high-frequency short breakout; `scan_stops.csv`.

## Key results

### High-frequency standalone LONG is not there (in these families)

- Among all standalone long configs with **n >= 180**: **0 positive net** (scan_side: 485 configs, all negative; scan_side2 also none).
- Best long n>=180: BRK ma3_slope weekday n24 atr0 vr1.2 s3 t4: n188, net **−7.66R**, PF0.955, DD−29.
- Best long overall: BRK ma3_slope london_ny n16 atr40 vr1.2 s3 t4: n130, +12.84R, PF1.11 — but n130 ≈ 5.6d/order, not 3–4d, and PF low.
- So **no high-frequency BTC long candidate**; high-frequency long whipsaw loses after fees/slippage.

### High-frequency standalone SHORT has a small raw edge, but not Gate-grade

Top standalone short candidates by net among n>=180:

| config | n | net R | avg R | PF | DD | order interval | early/current/val |
|---|---:|---:|---:|---:|---:|---:|---|
| no-trend BRK london_ny n16 atr40 vr1.2 s3 t4 | 274 | +27.127 | .099 | 1.115 | −32.3 | 2.6d | −11.8/+38.9/+29.4 |
| no-trend BRK asia n16 atr20 vr1.2 s3 t4 | 224 | +23.522 | .105 | 1.121 | −24.0 | 3.2d | +18.1/+5.5/+7.2 |
| no-trend BRK asia n24 atr20 vr0 s3 t4 | 208 | +18.125 | .087 | 1.100 | −23.4 | 3.5d | +9.3/+8.8/+5.6 |
| no-trend BRK ny_overlap n8 atr20 vr0 s3 t5 | 218 | +39.00 | .179 | 1.20 | −23.7 | 3.3d | (not split) |
| ma2_px55 short ny_overlap n16 atr0 s3 t4 | 142 | +25.19 | .177 | 1.211 | −17.5 | 5.1d | +12.3/+12.9/+14.7 |

- The first group has frequency in range but **avg R only ~0.1R and PF ~1.1** → bootstrap p05 negative.
- `ny_overlap n8 atr20 s3 t5` has better PF1.20 but bootstrap still **−0.084**; likely Gate reject.
- `ma2_px55 ny_overlap n16` is higher quality (PF1.21) but n142 → 5.1d/order, still outside 3–4d target.
- Combining two short setups (`ma2_px55 ny_overlap n16 s3 t4` + `PDVA short ny_overlap atr40 s3.5 t3`): lab n213 (3.4d), net +32.5R, avg .153, PF1.19, DD−18.1, quarter 6/9=.667, but bootstrap p05 **−0.068**; not Gate-grade.

### Exact Gate attempts (authoritative)

1. `btc_hf_short` 48-bar low breakdown, weekday, no trend, 3ATR SL/4R TP:
   - Gate **REJECT**: standard n340 −7.56R; no-timeout n279 −1.815R; avg −.022/−.007; PF0.97/0.99; boot −.202/−.213; quarter .333.
   - Lab standalone was misleading due side/combined and lab-vs-Gate differences; exact Gate rejected.
2. `btc_hf_short_asia` high-frequency Asia short (`n16 low`, ATR>=20, vol>=1.2, 3ATR SL/4R TP) — closest to target:
   - Gate **REJECT**: standard n212 +19.302R avg+.091 PF1.11 DD−24.12 boot **−.1409** quarter .625;
   - no-timeout n201 +20.644R avg+.103 PF1.118 DD−24.49 boot **−.1434** quarter .625; tp/sl 0/0.
   - Frequency: 201 trades / 722.9d ≈ **3.6d/order** — target met, but **bootstrap p05 negative** → not Gate.
   - Reports: `reports/btc-hf-short-asia-16low-atr20-vr12-s3-t4.*`.

## Conclusion (so far)

- **3–4d/order is achievable in count**, but the high-frequency BTC edges found are **thin** (avg ~0.1R, PF~1.1) and fail Gate bootstrap; the higher-quality short edge (PF~1.2, avg~0.18R) has only n142 (~5.1d/order).
- Long high-frequency setups tested are all negative for n>=180. **No high-frequency BTC long candidate.**
- This supports the earlier diagnosis: low frequency was not merely a Gate artifact; naive loosening gives more trades but not Gate-grade expectancy. A genuinely new edge is needed (new setup/regime, not just threshold loosening).
- No release/binding/live changes. BTC live remains `btc_pdva_r1`.

## Next ideas

- 1h regime + 15m pullback / VWAP/EMA band with **time-based** exits; test different entry styles.
- More independent setups (multi-branch short; long only if a real high-freq long edge exists).
- Block bootstrap / regime stability; exact Gate first on high-freq candidates.
- Consider that per-strategy 3–4d may be incompatible with current BTC edge; report tradeoff rather than force it.

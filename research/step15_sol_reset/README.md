# Step15 — SOLUSDT fresh long+short R&D (EMA21/55 default; EMA8 optional; EMA200 excluded)

**Status: initial data setup + first scan; no Gate PASS yet; SOL not in live binding.**

## Data setup (new — SOL had no local data)

- Registered `SOLUSDT` in `config/instruments.yaml` (precision_qty=2, precision_price=2, min_order_qty=0.01, sl_slippage_buffer=0.1; Binance USD-M perpetual).
- Fetched 720d SOLUSDT USD-M futures history via `src.stages.history` in 90-day windows:
  - 15m: 72,021 bars; 1h: 18,005 bars; range ~2024-12-02 → 2026-12-22.
- Built **70,678** observations in `data/research/sol_fut_15m_720d/SOLUSDT/observation` (2024-12-16 → 2026-12-22). Derived OI/LS/taker/funding only exist for the latest ~30d; observations were built with derived hidden (cross-assets disabled) so the 720d grid is usable. Therefore **funding/OI features are not available for full 720d**; price/volume/VP/EMA/ADX/ATR/session/CVD are.
- Features: `research/step15_sol_reset/sol_features.pkl` (70,678 × 160; includes next-open prices). SOL cost model uses `sl_slippage_buffer=0.1` (NOT BTC's 10).
- ExchangeInfo: `research/diagnostics/2026-12-22/sol_exchange_info.json`.

## Initial scan

`scan_sol.py`: 3,915 configs; BRK / PB / PDVA / CAP; 21/55 (8 optional); no EMA200; sessions all/weekday/London-NY/NY-overlap/Asia; ATR, volume, VP; existing 720d.

Top lab candidates (no-timeout; no Gate yet):
- BRK `ma2_slope all n20 atr60 vr1.2 s5 t8`: n67 +52.87R PF1.96 DD−17.87; long +9.43 / short +43.44; standard n258 +5.65R PF1.03 (weak).
- BRK `ma3_slope all n20 atr20 vr1.2 s5 t8`: n85 +51.57R PF1.72 DD−16.01; long +4.27 / short +47.30.
- BRK `ma3_px55 ny_overlap n96 atr40 vr1.2 s4 t6`: n84 +46.99R PF1.70 DD−12.43; long +5.19 / short +41.80; standard n144 +21.94R PF1.22.
- PB `ma3 weekday atr60 s4 t6 rsi55 vp=poc`: n61 +31.51R PF1.64; PB weak standard.
- PDVA / CAP: weak / mostly negative.

## Gate attempt — BRK3 REJECT

`sol_breakout` (`ma3_px55 ny_overlap n96 atr40 vr1.2 s4 t6`; both sides; no EMA200):
- `reports/sol-breakout-ma3px55-nyoverlap-n96-atr40-vr12-s4-t6.*` — **REJECT**:
  - standard: n138, net **+5.103R**, PF1.07, boot **−0.2209**, quarter .444;
  - no-timeout: n81, net **+39.910R**, PF1.66, boot **−0.0069**, quarter .778;
  - tp/sl fail 0/0.
- BRK1 (ma2_slope all) also has weak standard PF1.03; not Gate-worthy. No SOL Gate PASS yet.

## Current state

- SOL has no live binding / no release; BTC/XAUT/ETH live unchanged.
- No live changes; no orders.
- Next: search **dual-horizon SOL candidates** with robust standard + boot; price/VP/breakout/pullback; maybe use 30d funding/OI only as satellite; no 200; 8 optional.

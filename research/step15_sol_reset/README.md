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

## Round 2 — short-only breakout and standalone long checks

- Combined BRK top looked both-sides positive, but **standalone long is negative**:
  - BRK1 (`ma2_slope all n20 atr60 vr1.2 s5 t8`): standalone long noTO n81 −15.59R PF0.80; short noTO n58 +45.05R PF1.94; standalone short is the source of the combined edge.
  - BRK3 (`ma3_px55 ny_overlap n96 atr40 vr1.2 s4 t6`): long noTO n48 −3.24R PF0.93; short noTO n60 +31.54R PF1.65.
- **Short-only BRK1 Gate**: `sol-breakout-short-ma2slope-all-n20-atr60-vr12-s5-t8` — **REJECT**:
  - standard n136, +20.573R, PF1.27, boot −0.1396, quarter .667;
  - no-timeout n59, +40.550R, PF1.90, boot −0.0372, quarter .444.
  - Gate still rejects; no SOL candidate yet.
- **No SOL long candidate**; short-only still fails bootstrap/quarter.

## Current state (Round 2)

- SOL data/observations/features are ready (`data/research/sol_fut_15m_720d`, 70,678 obs; `sol_features.pkl`).
- SOL has **no Gate PASS**, no release, no live binding. BTC/XAUT/ETH live unchanged.
- Next: dual-horizon search targeting positive standard + no-timeout bootstrap and quarter stability; SOL short edge is promising but not Gate-ready.

## Round 3 — short-only dual-horizon search; still no Gate PASS

`scan_short_top.py` (108 short-only rows; BRK/PB/PDVA; both horizons + bootstrap):
- Best dual-boot lab: BRK ma3_slope ny_overlap n20 atr40 vr1.2 stop3 target4: n96/100, +35.95/+33.51R, PF1.50/1.48, boot +0.0208/+0.0173.
- Exact Gate for that candidate: **REJECT**:
  - standard n106, +17.435R, PF1.25, boot −0.1623, quarter .556;
  - no-timeout n103, +21.849R, PF1.29, boot −0.1603, quarter .556.
- Lab/Gate simulation mismatch persists for SOL (n and bootstrap differ); exact Gate authoritative. No SOL Gate PASS.
- Other short-only lab candidates with positive standard boot: none material; standalone long negative (no long candidate). SOL remains research only; no live change.

## Round 4 — additional short-only Gate attempt

`ma3` short-only, all sessions, n20, ATR≥60, vol≥1.2, stop5, TP8:
- `sol-breakout-short-ma3-all-n20-atr60-vr12-s5-t8` — **REJECT**:
  - standard n140, +19.273R, PF1.25, DD−19.85, boot −0.1329, quarter .667;
  - no-timeout n60, +39.476R, PF1.86, DD−16.86, boot −0.0627, quarter .444.
- No SOL candidate passes exact Gate. Long-only remains negative; short-only edge is real in lab but fails bootstrap/quarter in Gate.

**SOL research conclusion:** no Gate PASS long/short in current 720d; no SOL release/binding; BTC/XAUT/ETH live unchanged.


> **Archive note (2026-12-23):** old lab `scan_*.py` scripts and feature `.pkl` cache moved to `research/archive/old_scans_2026-12-23/`; release configs/strategies/reports remain here. See archive README.

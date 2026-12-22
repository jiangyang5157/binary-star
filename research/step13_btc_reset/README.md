# Step13 — BTC fresh long+short R&D (EMA21/55 default; EMA8 optional; EMA200 excluded)

**Scope: offline research only; current BTC live `trend_pullback_limit` untouched.** 720d BTC futures observations/features (69,398 rows); no raw re-pull/obs rebuild. 21/55 default; 8 optional; 200 not used in any new candidate. Open-minded families: breakout, pullback, prior-day VAH/VAL mean reversion; session, ATR, volume; long+short.

## Initial scan

`scan_btc.py`: 3,105 configs; BRK / PB / PDVA; both sides; features `m_*`, `h_ema*_slope`, `pd_*`, `hour/dow` (bar-open), ATR percentile, volume ratio. No EMA200.

### Promising but Gate not passed

| family / candidate | no-timeout | standard 72h | Gate |
|---|---|---|---|
| **PDVA ma2_px55 ny_overlap atr40 s3.5 t3** | n34 +16.69R PF1.81 DD−6.00 boot −0.0893 quarter 0.875 | n35 +17.62R PF2.03 DD−5.00 boot +0.0226 quarter 1.0 | **REJECT** (noTO bootstrap) |
| BRK ma2_slope asia n20 atr60 vr1.2 s5 t8 | n61 +61.17R PF2.36 DD−6.43 boot +0.176 quarter 0.75 | n114 −6.98R PF0.96 DD−20.87 boot −0.359 | **REJECT** (standard net) |
| PDVA ma2 london_ny atr20 s5 t4 | n87 +39.30R PF1.67 DD−15.23 | n118 −0.325R PF1.04 DD−19.85 | **REJECT** (standard net) |
| PB ma2 all atr60 s4 t6 | n133 +34.80R PF1.30 DD−24.37; long ≈ +2.69 / short +32.10 | not run | no Gate (weak) |

Artifacts: `scan_results.csv`, `scan_std_top.log`, `reports/`.

### Key finding: 72h standard vs no-timeout divergence

- Long-horizon breakout (5ATR stop / 8R TP) can be strong no-timeout (n61 +61.2R, boot +0.176) but **loses under 72h standard** (n114 −6.98R) because too many unresolved winners become 72h timeouts; Gate REJECT.
- Shorter PDVA (3.5ATR / 3R) resolves faster and is **positive in both horizons**; the closest candidate `ma2_px55 ny_overlap atr40` is REJECT **only because no-timeout bootstrap p05 −0.0893** (standard passes all criteria; n34).
- So next search should score **both 72h and no-timeout** up front, and seek slightly more n / bootstrap stability; do not accept no-timeout-only candidates.

### Long/short

- BRK top candidate: both sides positive in lab (long n33 +17.1R; short n35 +42.7R).
- PDVA ma2_px55 ny_overlap atr40: both sides positive (long n14 +4.06R; short n20 +13.87R).
- **No Gate-ready BTC long or short yet.**

## Current state

- Current BTC live remains old `trend_pullback_limit` (`btc_trend_pullback_limit_r1`, EMA8/21/55/200) — **not changed**.
- No live binding/config changes from this research; dashboard state unchanged.
- Next: dual-horizon scan; try PDVA atr20/atr60 and ma3 variants; improve n/bootstrap; only Gate PASS candidates go forward.

# BTCUSDT 15m — VP value-edge rejection v1（tailored scenario 1）— research result

- Date: 2026-12-20
- Scope: **scenario 1 only** — prior-day value-area (VAH/VAL) edge rejection; **tailored 15m version**, existing observation fields only; **no new data / no new observation version**.
- Data: `data_15m/BTCUSDT/observation`, 360d (2025-12-24 → 2026-12-19), 34,564 obs.
- Semantics: one-position/one-owner; **market entry next 15m open**; structural SL; fixed TP; 48h audit timeout; fee 0.1% each side + 10 USD slippage buffer; no partial/trailing/add/time-stop.
- Split: dev `< 2026-10-16` (296d); val `>= 2026-10-16` (64d); full 360d. Temporal consistency check; search inspected both → forward still required.
- Status: **research only; no new release; B0 unaffected; live binding unchanged.**

## 1. Data proxies used (no new data)

| VP concept | v1 proxy | note |
|---|---|---|
| prior-day session POC/VAH/VAL | `levels.prior_day.{poc,vah,val}` | exact summary; no prior-day HVN/LVN map |
| developing VP | `vp.rolling_24h.current` / `prior` / `migration` | **rolling 24h proxy**, not session-to-date; tested; worse than prior-day |
| current HVN/LVN | `vp.hvn` / `vp.lvn` | available; not used for fixed TP in the main scan |
| EMA 8/21/55 + slope | micro/macro EMA + `slope_atr` | used in filter ablation |
| volume | `volume.ratio_vs_ma`, previous ratio | one-bar proxy for “先放后缩”; not a full staircase |
| rejection candle | `patterns` current bar | hammer/bullish_engulfing vs shooting_star/bearish_engulfing |
| CVD | `cvd.state` only | no CVD divergence / orderbook absorption; not a primary filter |
| 5m two-bar confirmation | **15m adaptation** | one-bar / two-bar close based; no 5m data |
| 3-day LVN gaps | **dropped** | no history field |
| prior-day HVN/LVN | **dropped** | no full prior-day map |

## 2. Scenario-1 definitions scanned

At each 15m signal bar (then market entry next open):

- **Short**: price tests prior-day VAH, pierces `high > VAH`, closes back inside (`close < VAH`); mirror long at prior-day VAL (`low < VAL`, `close > VAL`).
- Variants:
  - `one_bar`: current bar pierce + close back inside
  - `one_bar_inside`: prior close inside VA + current pierce/reclaim
  - `two_bar`: prior close outside VA + current close back inside
  - `two_bar_fail`: prior high pierce + prior close inside + current close inside
  - `two_bar_any`: either bar pierces + current close inside
- **Structural SL**: short `max(high, previous high, VAH) + buffer×ATR` (long mirror); buffer 0.25/0.5/1.0/1.5/2.0 ATR.
- **TP** (fixed):
  - prior-day POC (`poc`)
  - opposite prior-day VA edge (`opp`)
  - fixed 1.5/2.0/2.5 R (`rr`)
- **RR gate**: net reward / (risk + slippage) ≥ 1.2; risk ≥ 0.25×ATR; reject if TP not on the correct side.
- **Filters tested**: macro alignment / macro-not-opposite / macro EMA55 slope; EMA21 slope; volume fade (`vol_ratio < prev`), volume <0.8/1.0; rejection patterns; `cvd.state`; combos. Macro range/ADX filter was not completed; no result below depends on it.

## 3. Result — without filters: no edge

Representative full-360d results (RR-gated; one-position; fee/slippage; 48h):

| variant | n full | net R | avg R | maxDD R | dev | val |
|---|---:|---:|---:|---:|---|---|
| one-bar short/long, buf0.5, TP opposite | 569 | -405.18 | -0.712 | -405.31 | n472 -344.4 | n96 -61.3 |
| one-bar, buf0.5, TP fixed 1.5R | 179 | -47.91 | -0.268 | -51.12 | n131 -26.6 | n47 -20.1 |
| one-bar_inside, buf0.5, TP opposite | 454 | -398.53 | -0.878 | -397.75 | n381 -339.2 | n72 -58.0 |
| two-bar, buf0.5, TP fixed 1.5R | 144 | -34.27 | -0.238 | -37.48 | n107 -21.0 | n36 -12.1 |
| two-bar, buf1.0, TP fixed 1.5R | 199 | -13.78 | -0.069 | -23.93 | n154 +0.65 | n44 -13.3 |
| two-bar, buf2.0, TP fixed 1.5R | 235 | -35.56 | -0.151 | -40.52 | n194 -17.9 | n41 -14.2 |
| rolling_24h proxy, one-bar, buf0.5, TP opposite | 972 | -669.29 | -0.689 | -669.12 | n805 -558.1 | n167 -111.2 |

- Every unfiltered family loses substantially; fees make the naive rejection strategy worse.
- prior-day VA is less bad than rolling-24h proxy, but still negative.
- More bars / more signals do not help: the mean-reversion edge at these edges is not present in the tested 15m sample.

## 4. Filter ablation — filters do not salvage it

Best positive-looking rows among filter combos (none is a quality candidate):

| variant | n | net R | avg R | maxDD R | dev | val |
|---|---:|---:|---:|---:|---|---|
| two-bar buf0.5 TP POC + macro alignment | 7 | +5.94 | +0.848 | -1.95 | n5 +6.24 | **n2 -0.30** |
| two-bar buf0.5 1.5R + macro-not-bull + volume fade | 22 | +3.00 | +0.136 | -3.63 | n14 +2.75 | n8 +0.24 |
| two-bar buf1.0 1.5R + volume fade | 88 | +6.33 | +0.072 | -9.00 | n62 +2.42 | n25 +5.05 |
| one-bar buf0.5 1.5R + macro-not-bull + pattern + volume fade | 15 | +3.96 | +0.264 | -2.47 | n14 +5.21 | **n1 -1.26** |
| two-bar buf0.5 TP POC + only macro alignment | 7 | +5.94 | +0.85 | -1.95 | n5 | n2 -0.30 |

- **No variant has both meaningful sample and quality**: the only dev/val-positive ones have n=22–88, avg R 0.07–0.14, and DD up to -9R; the highest-avg rows have tiny n (7–15) and fail val or have n<3.
- Macro alignment + pattern etc. sometimes removes losing trades but also cuts sample to single digits; this is not a validated edge.
- EMA filters / volume fade / rejection patterns / CVD state did not produce a robust positive region.
- The “A+ EMA21/POC/VAL resonance” idea cannot be tested reliably with this data because the filter combinations collapse to very few trades.
- **Quality gate fails**: compare B0 `macro_pullback_btc_v1` (48h: n=11, net +13.89, avg +1.263, PF 4.56, maxDD -2.57) — B0 remains the only quality candidate.

## 5. Why V1 likely failed / what it means

- BTC 15m prior-day VA edges are frequently **trend continuation**, not mean-reversion; value-edge rejection needs stronger regime/acceptance data than available.
- Market entry after the rejection bar is late relative to structure; structural SL just beyond the wick is often hit; RR gate removes many POC trades but not enough.
- 5m two-bar acceptance is not the same as 15m; the 15m adaptation cannot reproduce the original timing.
- Prior-day VA summary lacks HVN/LVN map and session-to-date developing distribution; our rolling-24h proxy is not the SOP’s developing VP.
- CVD divergence/absorption, 3-day LVN and full dynamic management were not built; V1 does not claim to have tested the full SOP.
- This is a **negative quality result for the tailored scenario-1 fixed-exit version**, not a proof VP can never work.

## 6. Recommendation

1. **Do not promote V1 to a release / live binding.** B0 stays saved; current BTC binding unchanged; no live.
2. **Do not build partial/BE/trailing/add/time-stop execution for this entry yet**: the simplified fixed-exit version does not show quality.
3. If the VP direction is still worth one more research iteration, test **scenario 2 (LVN break + retest)** separately, using current HVN/LVN and prior-day VA; do not mix with scenario 1.
4. Only if scenario 2 shows a clean dev/val signal should we consider adding session VP / 3-day LVN / CVD features or order-management execution.
5. Otherwise keep B0 and prioritize XAUT / other strategies.

## 7. Files / evidence

- This report: `research/step4/reports/step4-btc-vp-value-rejection-v1.md`.
- B0 report: `research/step4/reports/step4-btc-macro-pullback-v1.md`.
- Temporary research scripts (not committed): `/tmp/bs_vp_features.py`, `/tmp/bs_vp_rejection_scan.py`, `/tmp/bs_vp_scan2.py`, `/tmp/bs_vp_filter_scan.py`.
- Tests unchanged: 224 passed; config_validate 0/0; no strategy/live config changed.

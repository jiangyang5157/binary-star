# BTCUSDT 15m — EMA8/21/55 + VWAP + EMA8–21 pullback/rejection checklist — ablation

- Date: 2026-12-20
- Purpose: test whether the discretionary checklist (1H EMA fanning/slope + intraday VWAP side + 15m EMA8–21 pullback + rejection candle + volume contraction + structural stop/partial/trailing) can be adapted to the current 15m workflow and **beat `macro_pullback_btc_v1` (B0) on quality**.
- Data: `data_15m/BTCUSDT/observation`, 34,564 obs, 2025-12-24 → 2026-12-19; 15m decision grid; macro 1h.
- Semantics: one-position/owner; market entry next 15m open; fee 0.1% each side + BTC `sl_slippage_buffer=10`; **48h audit timeout**; R includes fees/slippage; no partial/trailing (current live execution supports fixed OCO only).
- Split: dev `< 2026-10-16` (296d), val `>= 2026-10-16` (64d), full 360d. Temporal check; search inspected full → **not a pristine untouched holdout**; forward required.
- Baseline: `macro_pullback_btc_v1` (B0) = macro alignment + micro close>EMA200/55 + RSI<40/>60 + close<=/>=EMA21; fixed SL 3ATR, TP 4R; 48h timeout.

## 1. Main verdict

**No checklist variant beats B0 on quality.** B0 remains the saved candidate; the checklist simplified for the current workflow is **not recommended for live binding**.

| variant | n | net R | avg R | win | PF | maxDD R | fee R | gross R | TP/SL/timeout |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **B0 macro_pullback (3ATR/4R)** | 11 | **+13.89** | **+1.263** | 72.7% | **4.56** | **-2.57** | 3.11 | 17.00 | 4/3/4 |
| C3 checklist + rejection + vol<0.6, 3ATR/3R | 140 | +39.60 | +0.283 | 42.9% | 1.43 | -19.75 | 33.07 | 72.67 | 45/71/24 |
| C3 checklist + rejection + vol<0.8, 3ATR/4R | 153 | +16.25 | +0.106 | 34.6% | 1.14 | -26.74 | 35.60 | 51.85 | 30/89/34 |
| C0 checklist zone touch, no filters, 3ATR/4R | 226 | -21.08 | -0.093 | — | — | -46.59 | — | — | 39/144/43 |

The checklist can produce more fills (140/360d ≈ 11.7/month vs B0 11/360d ≈ 0.9/month), but:
- avg R collapses (0.28 vs 1.26),
- maxDD explodes (-19.75R vs -2.57R),
- fee drag is huge (feeR 33.07 vs grossR 72.67 = **45.5%**; B0 = 18.3%),
- PF 1.43 vs 4.56, win 42.9% vs 72.7%.
It fails the quality gate. More trades ≠ better strategy.

dev/val for the two best checklist variants:
- C3 vol<0.6, 3R: dev n113 net +22.35 avg +0.198 DD -19.75; val n27 net +17.26 avg +0.639 DD -6.39.
- C3 vol<0.8, 4R: dev n123 net +11.31 avg +0.092 DD -24.23; val n30 net +4.94 avg +0.165 DD -7.90.

Both positive in val, but quality is far below B0. Treat C3 as a **higher-frequency exploratory branch**, not a candidate.

## 2. Definitions tested

Environment (long; short mirror):
- 1h macro `alignment == bullish_stack` / `bearish_stack` (this already encodes macro EMA8>21>55);
- 1h macro EMA55 `slope_atr` > 0 / < 0 (tested as a filter);
- micro close > EMA55 and > EMA200 (long; inverse short);
- optional VWAP side: `volume.vwap.utc_day.value` or `volume.vwap.session.value` (long above, short below).

Trigger (15m):
- **zone_touch**: long `low <= EMA8`, `low >= EMA21`, `close > EMA8`; short inverse (`high >= EMA8`, `high <= EMA21`, `close < EMA8`);
- alternatives tested: `reclaim` (only low<=EMA8 & close>EMA8), `reclaim_ema21`, `close` (close between EMA8 and EMA21);
- **rejection**: current-bar pattern `hammer` or `bullish_engulfing` (long); `shooting_star` or `bearish_engulfing` (short); extended set with morning/evening star tested separately;
- **volume contraction**: `volume.volume.ratio_vs_ma < threshold` (0.6/0.7/0.8/0.9/1.0). This is a **one-bar proxy**, not a true 3-bar "staircase" contraction; observation exposes `ma20/50`, ratio, z, percentile, not the full decline history. Thresholds 0.6 and 0.8 were explored; 0.6 is narrow and should be treated as parameter risk.
- CVD: only `volume.cvd.state` (neutral/bull/bear) available; no CVD divergence field. `cvd=='bull'`/`'bear'` yielded 0–1 trades in these setups; **not usable / not validated** here.
- large-trade absorption: only `large_trade_z`; no orderbook absorption; not used.

Exits:
- fixed `3×ATR` SL / `4R` TP (B0 baseline);
- fixed TP variants 1.5R, 2R, 2.5R, 3R, 3.5R, 4R, 5R (ATR×3 stop);
- **structural SL** = `min(low, EMA55) − buffer×ATR` (long; inverse short), buffer 0.25/0.5/1.0; TP = 1.5R/2R/2.5R/3R/4R; tested on B0 and C3;
- 48h timeout throughout.
- **Not tested:** 50% partial at prior high, BE, EMA21-close trailing, 2-bar EMA21 close exit, >3ATR acceleration exit. These are **not supported by current live OCO execution**; implementing them is an execution project, not a strategy parameter. Given the simplified checklist entry/exit does not beat B0, building that complexity is not justified now.

## 3. Ablation — checklist entry

B0 baseline (48h): dev n6 +6.75; val n5 +7.14; full n11 +13.89 (avg 1.263, DD -2.57).

C0 = checklist environment + EMA8–21 zone touch, **no VWAP/rejection/volume**, fixed 3ATR/4R:

| step | dev | val | full |
|---|---:|---:|---:|
| C0: no VWAP / rejection / volume | n181 -23.28 | n44 +3.41 | n226 -21.08 |
| C0 + VWAP utc_day | n175 -18.06 | n43 -0.55 | n219 -19.82 |
| C0 + rejection | n152 -14.61 | n35 +8.64 | n187 -5.97 |
| C0 + volume<0.8 | n160 -9.72 | n36 +6.26 | n197 -4.66 |
| C0 + rejection + volume<0.8 (4R) | n123 +11.31 | n30 +4.94 | n153 +16.25 |
| C0 + rejection + volume<0.6 (3R) | n113 +22.35 | n27 +17.26 | n140 +39.60 |

Observations:
- `zone_touch` / `reclaim` / `close` alone are all noisy/negative; hundreds of trades, avg R negative.
- **Rejection + volume contraction together** flip the checklist to positive; individually they do not. That is a real interaction signal, but the resulting avg R/DD/fee quality is poor.
- VWAP side **does not help**: on B0 it cuts 11 trades to 4 (full -0.04R); on C0 it slightly worsens full. `utc_day` and `session` both tested.
- Macro slope: B0+macro_slope produces the **same** trades as B0 (macro alignment already implies the slope sign in this sample); no incremental information.
- Micro EMA fanning: negligible difference in C0 (touch sync/micro false vs true); not the useful part.
- Changing pattern set: extended set reduced net; engulf-only val negative at 3R; not robust. Base rejection set (hammer/engulfing) is what was used for C3.

### Volume threshold sensitivity (C3 rejection, 3ATR stop, 3R TP)

| `ratio_vs_ma <` | n full | net R | avg R | maxDD |
|---:|---:|---:|---:|---:|
| 0.6 | 140 | +39.60 | +0.283 | -19.75 |
| 0.7 | 154 | +29.01 | +0.188 | -14.67 |
| 0.8 | 161 | +22.62 | +0.141 | -14.40 |
| 0.9 | 166 | +9.24 | +0.056 | -28.09 |
| 1.0 | 172 | +3.71 | +0.022 | -34.07 |

The 0.6 result is the best net but is a narrow, post-hoc-looking region; do not treat as proof. Volume contraction is clearly important (no filter negative), but the exact "staircase" rule was not available.

### C3 with 3ATR stop, TP variants (vol<0.6 unless noted)

| TP | n full | net R | avg R | maxDD |
|---:|---:|---:|---:|---:|
| 1.5R | 167 | +16.61 | +0.099 | -20.74 |
| 2.0R | 157 | +25.55 | +0.163 | -19.29 |
| 2.5R | 146 | +26.92 | +0.184 | -20.83 |
| **3.0R** | 140 | **+39.60** | +0.283 | -19.75 |
| 4.0R | 132 | +27.90 | +0.211 | -28.19 |

Even the best TP/vol combination has `avgR < 0.3` and `DD ~20R`.

## 4. Ablation — filters on B0 / exits

| variant | full n | net R | avg R | maxDD |
|---|---:|---:|---:|---:|
| **B0 (3ATR/4R)** | 11 | **+13.89** | **+1.263** | **-2.57** |
| B0 + VWAP utc_day | 4 | -0.04 | -0.011 | -1.36 |
| B0 + VWAP session | 1 | -1.33 | -1.328 | -1.33 |
| B0 + rejection | 2 | -0.13 | -0.065 | -1.19 |
| B0 + volume<0.8 | 5 | +5.68 | +1.135 | -1.36 |
| B0 + volume<1.0 | 7 | +9.72 | +1.388 | -1.36 |
| B0 + macro slope | 11 | +13.89 | +1.263 | -2.57 (identical) |
| B0 + micro EMA8–21 zone | 0 | — | — | — |
| B0 + CVD state | 1 | +2.98 | +2.978 | 0.0 |
| B0 + rejection + vol<0.8 | 0 | — | — | — |

B0 TP sensitivity (3ATR stop): 1.5R +8.13; 2R +7.92; 2.5R +10.76; 3R +10.00; 3.5R +11.94; **4R +13.89**; 5R +14.25. 4R is a good point; 5R has more timeouts. Lower "checklist-like" targets (1.5–2R) do **worse** on this candidate.

Structural SL variants (B0): all materially worse; e.g. buffer 1.0/2R full +0.94 vs +13.89; small buffer (<0.5ATR) causes huge R losses via gap/tight stop; structural SL/2R is not the missing edge. Same for C3 touch+rejection+vol80: structural exits were mostly negative (e.g. buffer 1.0/2.5R full +1.88 vs fixed 3ATR/4R +16.25; quality poor).

## 5. Quality conclusion

**B0 `macro_pullback_btc_v1` remains the quality winner and the saved candidate.**
- Avg R 1.26, PF 4.56, maxDD -2.57R, fee/gross 18.3%, dev/val positive; n=11 (low frequency).
- Checklist simplified variant C3: higher fills (140/360d) and positive full/dev/val, but avgR 0.28, PF 1.43, DD -19.75R, fee/gross 45.5%; **fails quality gate**.
- The checklist's useful ingredients appear to be **rejection + volume contraction on a pullback**, not VWAP/macro slope/micro fanning/structural stops. However the positive result depends on a narrow volume threshold and many filter variants; needs prospective validation, not live.
- **No live binding changes**; no new release added for checklist; keep `macro_pullback_btc_v1` saved and current binding unchanged.
- Full checklist trade management (partial/BE/EMA21 trailing/acceleration) is **not implemented in live** and was not tested; do not add execution complexity for an entry that fails a simplified quality test.

## 6. Next steps

1. Keep B0 as the BTC candidate; paper/forward it.
2. If a higher-frequency branch is wanted later: freeze **C3 vol<0.6, 3ATR/3R** as a research-only variant; first test the true volume-staircase definition from raw bars and OOS/forward, then consider structural/partial/trailing exit research.
3. Move on to XAUT 15m candidate; both symbols ready → bind; then add symbols.
4. Do not tune C3 on val; do not treat 360d as proof; true OOS = forward.

## 7. Reproduce / evidence

- Research feature cache / scratch scripts used: `/tmp/bs_checklist_features.py`, `/tmp/bs_checklist_research.py`, `/tmp/bs_checklist_ablation2.py`, `/tmp/bs_checklist_focus.py` (temporary; not committed).
- Summary JSON: `research/step4/grid15m/btc_checklist_ablation_summary.json`.
- Baseline report: `research/step4/reports/step4-btc-macro-pullback-v1.md`.
- 360d build complete: BTC 34,564 decisions/observations; XAUT 24,332; old-binding decisions/audits also rebuilt for baseline.
- Tests still 214 passed; no strategy code/config changed for checklist.

# BTCUSDT 15m — VP scenario 2（LVN breakout + retest）— research result

- Date: 2026-12-20
- Scope: **scenario 2 only** — prior-day VAH/VAL breakout with volume, accepted outside, retest boundary, rejection, market entry; fixed structural SL + fixed target; no partial/trailing/add/time-stop.
- Data: `data_15m/BTCUSDT/observation`, 360d, 34,564 obs; existing observations only; **no new data**.
- Semantics: 15m; market next-open; one-position; fee 0.1%×2 + BTC buffer 10 USD; 48h timeout; RR gate net ≥1.2.
- Split: dev `<2026-10-16`; val `>=2026-10-16`; full 360d. Temporal check; forward required.
- Status: **research only; no new release; B0 unaffected; live binding unchanged.**

## 1. Rules / state machine

- **Breakout (long)**: `close > prior-day VAH` + bullish body (`close > open`) + volume expansion (`volume.ratio_vs_ma >= threshold`); mirror short: `close < prior-day VAL`, red body, volume expansion.
- **Acceptance**: setup stays valid while close remains outside the boundary; `accept_bars` parameter (1 or 2).
- **Retest (long)**: after breakout (within `max_wait` bars), a bar `low <= prior-day VAH` and `close > VAH`; mirror short: `high >= VAL`, `close < VAL`.
- **Filters tested**: retest volume fade (`vol_ratio < breakout vol`, or `<1.0`), current-bar rejection patterns (hammer/bullish_engulfing vs shooting_star/bearish_engulfing), macro alignment, macro EMA55 slope, EMA21 slope, current `vp.lvn` presence on breakout side, CVD state; combos.
- **SL**: long `min(retest_low, VAH) − buffer×ATR`; short `max(retest_high, VAL) + buffer×ATR`; buffer 0.5 / 1.0 ATR.
- **TP**: next current HVN center on the breakout side (`vp.hvn`) or fixed 2.0/2.5/3.0R.
- **No LVN retest-edge / no prior-day HVN/LVN / no 3-day LVN / no CVD divergence / no 5m**; current HVN/LVN is rolling 15m VP, not prior-day session map.

## 2. Baseline — no filters

| variant | n full | net R | avg R | maxDD | dev | val |
|---|---:|---:|---:|---:|---|---|
| vol≥1.0, 2R, buf0.5 | 257 | -109.32 | -0.425 | -111.13 | n203 -94.3 | n54 -15.1 |
| vol≥1.0, 2R, buf1.0 | 297 | -104.71 | -0.353 | -110.87 | n245 -96.3 | n52 -8.4 |
| vol≥1.2, 2R, buf0.5 | 237 | -109.78 | -0.463 | -110.17 | n188 -89.4 | n49 -20.4 |
| vol≥1.2, 2R, buf1.0 | 273 | -94.26 | -0.345 | -99.09 | n226 -83.5 | n47 -10.8 |
| vol≥1.5, 2R, buf0.5 | 195 | -81.76 | -0.419 | -85.25 | n158 -65.9 | n37 -15.8 |
| vol≥1.0, TP next HVN, buf1.0 | 62 | -27.56 | -0.445 | -38.50 | n51 -34.8 | n11 +7.26 |
| vol≥1.2, TP next HVN, buf1.0 | 55 | -30.70 | -0.558 | -36.15 | n48 -30.2 | n7 -0.46 |
| vol≥1.5, TP next HVN, buf1.0 | 42 | -23.36 | -0.556 | -30.64 | n36 -24.2 | n6 +0.80 |

- All unfiltered variants are strongly negative; the only val-positive HVN rows are small and dev-negative.
- Higher volume threshold reduces trades but does not create edge; higher buffer reduces loss rate but still negative.
- `accept_bars=1` vs 2 produced identical signal counts in this implementation (retest bar close counted as the second outside close); it is **not** a meaningful separate ablation; treat as one acceptance definition. Do not claim acceptance-filter evidence.

## 3. Filter ablation (representative: vol≥1.2, 2R, buf1.0)

| filter | n full | net R | avg R | dev | val |
|---|---:|---:|---:|---|---|
| none | 273 | -94.26 | -0.345 | n226 -83.5 | n47 -10.8 |
| macro alignment | 120 | -40.80 | -0.340 | n96 -35.8 | n24 -5.0 |
| macro EMA55 slope | 212 | -63.60 | -0.300 | n173 -48.3 | n39 -15.3 |
| EMA21 slope | 210 | -71.73 | -0.342 | n174 -69.7 | n36 -2.0 |
| rejection pattern | 101 | -44.02 | -0.436 | n83 -41.2 | n18 -2.8 |
| volume fade | 221 | -92.38 | -0.418 | n181 -78.7 | n40 -13.6 |
| vol<1.0 retest | 137 | -70.92 | -0.518 | n113 -60.4 | n24 -10.5 |
| LVN presence | 162 | -60.45 | -0.373 | n134 -48.1 | n28 -12.4 |
| CVD state | 110 | -39.74 | -0.361 | n95 -34.0 | n15 -5.8 |
| macro align + rejection + fade | 33 | -6.60 | -0.200 | n25 -4.6 | n8 -2.0 |
| macro align + rejection + fade + LVN | 18 | -5.68 | -0.316 | n13 -2.4 | n5 -3.3 |
| EMA21 slope + rejection + fade | 58 | -14.49 | -0.250 | n44 -17.0 | n14 +2.55 |

**No filter combination in this scan produced a full/dev/val positive result.** All filtered rows remain negative or have positive val only with dev negative. No candidate.

## 4. Verdict

- **Scenario 2 fails quality as well**: no unfiltered or filtered variant is a viable candidate in 360d BTC 15m under current semantics.
- The next-HVN target did not help; volume expansion, rejection pattern, EMA filters, LVN presence, CVD state and volume fade did not salvage the breakout/retest entry.
- Together with scenario-1 report: **the tailored VP fixed-exit versions do not currently beat B0 `macro_pullback_btc_v1`.**
- **No new release; no live binding; B0 remains quality winner; no new data added.**

## 5. Recommendation

1. Stop VP fixed-exit research for now; do not add partial/trailing/add/time-stop execution for a failing entry.
2. Keep B0 `macro_pullback_btc_v1`; proceed with XAUT / other strategy work.
3. Revisit VP only if new data (true session/developing VP with prior-day HVN/LVN, CVD divergence/absorption, 5m) or a different, more selective hypothesis is available; do not reuse `vp_regime`.
4. If revisited, pre-register a single hypothesis and a small ablation; avoid scanning more thresholds in 360d.

## 6. Evidence

- This report: `research/step4/reports/step4-btc-vp-lvn-breakout-v1.md`.
- Scenario-1 report: `research/step4/reports/step4-btc-vp-value-rejection-v1.md`.
- B0: `research/step4/reports/step4-btc-macro-pullback-v1.md`.
- Scratch scripts (not committed): `/tmp/bs_vp_lvn_scan.py`, `/tmp/bs_vp_lvn_filter_scan.py`.
- Tests unchanged: 224 passed; config_validate 0/0; no live/strategy config changed.

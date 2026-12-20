> **Historical research (2026-12-20):** old Step4/VP research; not current live-bound. Current assets are BTC Trend Pullback Limit + XAUT Trend Pullback Short / VAL Reclaim Long; old VA68/partial data deleted 2026-12-21.

# Macro-VP research — old-main-inspired 0-LLM experiments (2026-12-20)

**Status:** research only; no production binding/live change. Configurable configs + strategy adapter; raw output JSON in `research/step4/reports/main-vp-*.json`.  
**Source of idea:** old `main` Sniper/Binary Star: macro VP 1h×336 (14d), VA 84%, POC/VAH/VAL + HVN/LVN, deterministic anchor/target/SL geometry; LLM only picked direction/template. See [`main-branch-vp-reference.md`](main-branch-vp-reference.md).

## What was tested

`research/step4/strategies/main_vp.py:main_vp` + `--sequence-strategy` in `scripts/research_audit.py`:

- **Terrain**: macro VP recomputed from raw **macro bars**; `vp_bars` defaults to **active profile `windows.macro_bars`** (336 for current 15m profile) and macro interval from profile — **not** a hardcoded 1h/15m.
- **VA ratio**: from **config** (`va_ratio`); tested **84%** (old main) and **86%** (user note).
- **Strategy configs**: all thresholds/bands/targets/filters in YAML under `research/step4/configs/main_vp_*.yaml`; nothing strategy-specific fixed in code.
- **Micro grid**: current 15m observations; **no 5m added** (user decision; 5m complexity/value not justified).
- **Exit**: fixed full TP (no partial/trailing yet); TP at POC / opposite VA / fixed RR; `tp_early_atr` supported.
- **Band/SL**: VA boundary band half-width `band_atr` (ATR), SL beyond **band far edge** + `buffer_atr` ATR by default; `sl_ref: band_avg` variant uses band average instead.
- **Role flip/retest**: stateful 15m break outside VAH/VAL → retest band + close back outside → entry (market next open or limit at broken boundary); SL beyond band far edge; TP fixed RR by default.
- **Anchor**: old-main geometry reference: nearest same-side POC/HVN/LVN limit anchor; TP nearest VAH/VAL/next anchor; SL `entry ∓ buffer_atr × macro ATR`; `bias: trend` (ADX direction) or fade (below/above POC).
- **Filters**: optional macro ADX range filter (`adx_max`), all config.
- **Costs**: originally 0.1% taker each side; **updated 2026-12-20 to actual BNB-discounted 0.075%/side** (`config/execution.yaml taker_fee_rate: 0.00075`); BTC 10 USD stop slippage; one-position/busy; 48h audit timeout; dev/val/full via `research_audit`.

## Results (BTCUSDT 15m, 360d; full unless noted)

| variant | n | enter | net R | gross R | fee R | avg R | win | PF | TP/SL/TO | dev net | val net |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|
| edge POC, VA84 | 182 | 1583 | **−88.80** | −20.08 | 68.72 | −0.488 | 19.2% | 0.56 | 27/145/10 | −69.5 | −19.3 |
| edge POC, VA86 | 173 | 1523 | **−76.29** | −12.64 | 63.65 | −0.441 | 21.4% | 0.59 | 23/134/16 | −55.2 | −21.0 |
| edge opposite TP, VA86 | 169 | 1524 | **−84.85** | −22.35 | 62.50 | −0.502 | 17.8% | 0.55 | 2/136/31 | −50.2 | −34.7 |
| edge POC, VA84, ADX≤20 | 57 | 455 | **−42.77** | −17.88 | 24.89 | −0.750 | 15.8% | 0.37 | 6/47/4 | −33.3 | −9.5 |
| edge POC, VA84, SL=band avg | 220 | 1584 | **−150.72** | −40.47 | 110.25 | −0.685 | 14.5% | 0.47 | 21/188/11 | −126.2 | −24.5 |
| edge RR1.5, VA84, ADX≤20 | 67 | 455 | **−30.69** | −0.09 | 30.60 | −0.458 | 38.8% | 0.46 | 27/39/1 | −24.7 | −6.0 |
| flip/retest, market, VA84 | 132 | 427 | **−21.41** | **+15.43** | 36.85 | −0.162 | 39.4% | 0.79 | 47/80/5 | −25.1 | **+3.7** |
| flip/retest, limit, VA84 | 117 | 427 | **−34.71** | +9.89 | 44.60 | −0.297 | 36.8% | 0.66 | 43/74/0 | −39.6 | +4.9 |
| anchor, trend bias, VA84 | 403 | 9042 | **−178.55** | **+13.91** | 192.45 | −0.443 | 31.3% | 0.56 | 119/277/7 | −158.0 | −20.5 |
| anchor, fade bias, VA84 | 513 | 8614 | **−291.53** | −23.23 | 268.30 | −0.568 | 27.1% | 0.49 | 134/374/5 | −254.1 | −38.7 |
| **flip/retest, market, wide stop (2.5 ATR risk)** | 105 | 1406 | **−6.86** | **+6.06** | 12.92 | −0.065 | 39.0% | 0.88 | 22/43/40 | −12.4 | +5.5 |
| flip/retest, market, RR1.5 (1 ATR risk) | 144 | 427 | **−19.73** | **+20.22** | 39.95 | −0.137 | 47.2% | 0.80 | 64/76/4 | −26.2 | +6.5 |
| **edge POC, VA84, wide stop (2.25 ATR risk)** | 103 | 1450 | **−10.23** | **+8.03** | 18.26 | −0.099 | 39.0% | 0.86 | 25/58/20 | −6.3 | −3.9 |

(TP/SL/TO counts are resolved trades; `enter` includes busy/pending signals; full JSON has integrity checks.)

## Interpretation

0. **Two failure modes, not "too complex":**
   - **No robust directional edge**: tight-stop edge fade is gross-negative; flip/retest gross is only ~+0.12R/trade; anchor gross ~+0.03R/trade. Adding complexity/filters did not create edge.
   - **Cost vs stop width**: tight structural stops (~1 ATR risk) make feeR 0.28–0.48R/trade. Widening stop to 2.25–2.5 ATR **dramatically improves** results (edge gross −20→+8R; flip net −21.4→−6.9R; feeR 0.38→0.18 / 0.28→0.12; win 19→39%), but **still net-negative**; flip wide is only near break-even (dev −12.4, val +5.5). So tight structural stop was a major reason for the bad headline, but not the only one; even with wider stops there is no proven net edge.
   - **Trade frequency/selection**: 0-LLM anchor mode fires 9k signals; old main had LLM direction/template + Sniper gate. Without that selection, nearest-anchor entries are mostly low-edge. "SL/TP accurate" is geometry; it is not proof of entry edge.
   - **Cost math**: need average gross R/trade comfortably above feeR/trade. Edge fade tight: gross −0.11R vs fee 0.38R; flip tight: gross +0.12R vs fee 0.28R; B0: avg +1.26R vs fee 0.28R (only 11 trades). Most VP variants are on the wrong side of this arithmetic; widening stop reduces feeR but also changes gross/win.

1. **Old-main 84/86% macro 14d VP + 15m boundary fade does not rescue VP.**
   - Edge fade is negative **gross** (−20R VA84, −12.6R VA86) before fees; fees add ~0.35–0.38R/trade. Direction/entry is the problem, not just costs.
   - VA86 is slightly less bad than VA84 but still negative; no quality candidate.
   - Adding a macro ADX≤20 range filter cuts sample (n182→57) and makes average worse; it does not produce an edge.
1b. **Band far edge vs band average for SL**: band far edge (VA84 POC default) is better than band average (−88.8R vs −150.7R), but both are negative; band far edge + ATR buffer is the right *geometry* direction, not a fix for no edge.
3. **TP earlier (`rr1.5`) with ADX range filter**: gross ~break-even (−0.09R over 67), fees −30.6R; still no net edge. Full POC TP is not the only issue.
4. **Role flip/retest is the only branch with positive gross (+15.4R market, +9.9R limit) and val positive (+3.7R/+4.9R)** — but dev is −25.1R, full net −21.4R; feeR ~0.28/trade eats the small gross edge. It is implementable on 15m (state machine) and worth a **focused** follow-up if desired, but not a candidate yet; full-sample/ dev fail.
5. **Old-main anchor geometry (trend/fade) 0-LLM overfires**: 9,000+ enter signals, 400–500 accepted; gross is slightly positive for trend (+13.9R) but fee 192R → −178.6R net. Old main had LLM direction/template + Sniper gate; without that, nearest-anchor limit entries are not selective. This does not verify the old LLM edge.
6. **No 5m**: not added; 15m-only result. No partial/trailing implemented; research TP is full at POC/opposite/RR.

## PNG / visualization question

- **Old main**: PNG was **not independent** from VP. `MarketObserver.observe()` loaded `raw.macro_klines` (1h×336) and `raw.micro_klines` (15m×192), computed macro VP from macro window, and `_generate_snapshots()` rendered **macro PNG from m_df** and **micro PNG from n_df** with the same macro VP context. So PNG VP = strategy VP = macro 1h×336; micro PNG shows the micro window with the same macro VP overlay.
- **Current Step4/develop**: there is **no PNG/LLM visual read in the active observation→decision path** (current `src/pipeline` has no chart generator; `read` stage is gone; research uses Observation JSON). So there is nothing to update now and no PNG/VP mismatch in current code.
- **If we later reintroduce PNG / LLM read**: treat PNG as a **view of the same Observation**, not a separate period:
  - derive macro window from the active profile (`macro_interval`, `windows.macro_bars`) — for old-main-like config it is 336×1h, but not hardcoded;
  - VP overlay in PNG should use the **same VP terrain/config** (VA, node params, window) as the strategy/observation; label macro VP (14d) on the macro pane; micro pane can show same macro VP levels over the micro window (and optionally clearly-labelled micro VP);
  - if production taxonomy changes to VA 84/86, change `config/observation.yaml` (new observation version), then both VP and PNG follow; don't change PNG separately.
  - do not show a different "PNG period" VP than the strategy's VP; that would make the LLM/human see contradictory structure.

## Next (only if continuing VP)

1. **Flip/retest focus** (only positive gross branch): try `retest` with `target=next` (next HVN/LVN) or POC, and/or trade only val-period; not sweep all params blindly. Check whether gross edge survives dev; currently dev negative.
2. **Old-main anchor + explicit regime/template**: replace our weak ADX/fade proxies with a **single explicit template** (e.g. trend pullback only, no 9k entries); old main used LLM/gate; 0-LLM needs a narrower direction rule, not more anchors.
3. **VA ratio** is now real in config; **VA84 vs 86** difference mostly widened bands (VA84: 84% vol; 86% wider) — tested; not a rescue.
4. **Do not add 5m / partial/trailing** until a gross-positive, dev-positive entry exists; current all fail before management.
5. **No production binding/live changes** from this research.

## Reproduction

```bash
python3 scripts/research_audit.py --symbol BTCUSDT \
  --config research/step4/configs/main_vp_edge_fade_poc_va84.yaml \
  --sequence-strategy research/step4/strategies/main_vp.py:main_vp \
  --timeout-hours 48 --split all \
  --out /tmp/main-vp.md --json-out /tmp/main-vp.json --csv-out /tmp/main-vp.csv
```

Change `--config` to `main_vp_edge_fade_poc_va86.yaml`, `main_vp_flip_retest_va84_wide.yaml`, `main_vp_flip_retest_va84_rr15.yaml`, `main_vp_edge_fade_poc_va84_widestop.yaml`, `main_vp_edge_fade_poc_va84_range.yaml`, `main_vp_flip_retest_va84.yaml`, `main_vp_anchor_trend_va84.yaml`, etc. For VA/window: `va_ratio`, `vp_bars` (default profile macro bars), VP node params all in YAML; macro/micro intervals/windows come from the active timeframe profile.


## Context selector test (1h POC/HVN/LVN/swing + 15m rejection + RANGE/trend pullback)

Implemented as `mode: context` in `main_vp.py` (configs `main_vp_context_va84_*.yaml`):

- 1h structure from macro VP: POC / HVN / LVN + 1h swing highs/lows; band half-width `band_atr` × macro ATR.
- 15m confirmation: **low enters support band + close back above band + bullish body + lower wick ≥ `reject_wick_atr` × micro ATR** (short mirror).
- Direction/regime selector:
  - 1h RANGE (`macro_trend_range`): support rejection → long; resistance rejection → short (only inside VA).
  - 1h TREND UP: support rejection → long (pullback only); TREND DOWN: resistance rejection → short. Never counter-trend fade.
  - no trade in ambiguous regime.
- Entry: market next 15m open after confirmation close.
- SL: **band far edge + buffer_atr × macro ATR** (base buffer 2.0 ATR; tested 1.5).
- TP config: 1h POC / opposite VA edge / next 1h HVN.

| variant | n | enter | net R | gross R | fee R | avg R | win | PF | TP/SL/TO | dev net | val net |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|
| context rejection, TP=POC | 78 | 591 | **−12.32** | **−1.95** | 10.38 | −0.158 | 41.0% | 0.74 | 18/38/22 | −8.8 | −3.5 |
| context rejection, TP=next HVN | 151 | 1210 | **−20.54** | **−0.03** | 20.51 | −0.136 | 41.7% | 0.77 | 40/72/39 | −16.1 | −4.4 |
| context rejection, TP=opposite VA | 178 | 2481 | **−49.19** | −25.83 | 23.36 | −0.276 | 35.4% | 0.56 | 24/88/66 | −31.4 | −18.3 |
| context rejection, TP=opp, buffer=1.5 ATR | 202 | 2694 | **−56.34** | −25.05 | 31.29 | −0.279 | 36.1% | 0.59 | 33/113/56 | −32.9 | −22.7 |

**Finding:** the conditional selector **does improve over unconditional fade** (edge fade VA84 gross −20.1R → context POC gross −1.95R / next HVN gross ≈0R), so the direction/regime layer matters. But **gross is still not above zero enough to pay fees**; POC is the best target but net −12.3R, dev −8.8 / val −3.5. With buffer 2.0 ATR feeR is only ~0.13/trade, so we need ~+0.13R/trade gross edge; context POC gross is ~−0.025R/trade. Still no quality candidate.

This test covers the **rejection/fade branch** of the conditional selector. The **acceptance/breakout branch** (close outside band + hold/retest → role flip) is the earlier `flip_retest` test: gross +15.4R but fee 36.9R/net −21.4R (wide stop net −6.9R). A combined selector would need both branches and a filter that keeps only high-quality ones; not implemented yet.


## Fee correction 0.075%/side (2026-12-20)

Actual Binance Spot Margin taker is **0.075%/side** with BNB fee payment (0.1% × 0.75). `config/execution.yaml` updated to `taker_fee_rate: 0.00075`; no dual-notional complexity (still `fee = 2 × rate × entry`; small approximation accepted). `feeR` is 25% lower than the 0.1% tables above; conclusions unchanged.

Key variants rerun at 0.075%:

| variant | n | gross R | fee R | net R | dev / val |
|---|---:|---:|---:|---:|---|
| context rejection, TP=POC | 78 | −1.95 | 7.79 | **−9.73** | −6.62 / −3.11 |
| context rejection, TP=next HVN | 151 | −0.03 | 15.38 | **−15.41** | −11.58 / −3.83 |
| context rejection, TP=opp, buffer=1.5 ATR | 202 | −25.05 | 23.47 | **−48.51** | −26.17 / −21.77 |
| flip/retest wide stop | 105 | +6.06 | 9.69 | **−3.63** | −9.60 / +5.97 |
| edge fade POC wide stop | 103 | +8.03 | 13.70 | **−5.67** | −2.24 / −3.43 |

All still negative; no candidate. B0 at the same 0.075% fee: full n11 **+14.668R** (was +13.890 at 0.1%); dev +7.249 / val +7.419. B0 remains the only quality candidate; VP unchanged. Reports: `reports/main-vp-*_fee075.json`, `reports/b0-fee075.json`.


## Round 2 — conditional selector → VP Role-Flip Short v1 candidate (2026-12-20)

After the context-rejection test (gross ≈0, fee kills), extended the 1h-structure + 15m selector:

- **EMA-trend context rejection** (`main_vp_context_va84_ema_poc`): full n70 gross +2.23R, fee 6.81, net −4.58R; dev −1.50, val −3.08 — still no net.
- **Joint range-fade + trend-continuation**: full n154 net −8.95R; range fade dragged; dropped.
- **Trend role-flip + 1h EMA/flags + aux filters** found the first positive VP-primary branch:
  - 1h bear regime (`macro_trend_down`), 15m close below macro VP VAL, wait retest ≤8h, retest close below VAL, micro CVD not bull + volume ratio ≥1, market next open, SL = VAL + 1.25 ATR, TP=2R, 48h, one-position, 0.075% fee.
  - **VP Role-Flip Short v1**: full **n42 net +14.182R** (gross +20.455, fee 6.273, avg +0.338, win 52.4%, PF 1.64, DD −10.02); dev +10.205R (n31), val +3.977R (n11). Monthly 7/12 positive.
  - Long side fails (n42 net −10.59); XAUT same config fails (n23 net −2.61); candidate is BTC short-only/regime-specific. B0 still higher risk-adjusted quality.
  - More details + ablations: `research/step4/reports/step4-btc-vp-roleflip-short-v1.md`; config `research/step4/configs/vp_roleflip_short_v1.yaml`; JSON `reports/step4-btc-vp-roleflip-short-v1.json`.

- v1 robustness: bootstrap 95% CI on mean R −0.09..+0.77 (p≈0.065); quarterly Q1 +9.88, Q2 +3.92, Q3 −7.80, Q4 +8.18; 7/12 months positive; at old 0.1% fee net +12.09R. Limit entry/micro-EMA/VA86 probes worse. Candidate is first VP-primary research candidate, not live-ready.


## Round 3 — VP Role-Flip Short 4R (current best VP candidate)

Extending target R from 2R to **4R** (same 1h bear regime + macro VP VAL role-flip + 15m retest + CVD/volume, flags trend) materially improved net/avg/PF:

- **Full n39: net +27.542R, gross +33.252, fee 5.711, avg +0.706R, win 43.6%, PF 2.12, DD −10.16**; dev +22.283 (n29) / val +5.258 (n10).
- Bootstrap mean 95% CI **+0.010..+1.424**, P(mean≤0) ≈ 0.023. Monthly 7/12 positive; Q3 −7.80R is the weak quarter; Q1 +16.91 / Q2 +11.79 / Q4 +6.64.
- 4R robust to trend filter: flags +27.54 vs ema_stack +27.24. **5R worsens** (n38 net +14.33); 3R +14.73; **4R sweet spot**.
- Still short-only BTC; long side negative; XAUT 4R −5.51R; range fade/joint failed; no 5m/partial/trailing; not live-bound.
- Report: `research/step4/reports/step4-btc-vp-roleflip-short-4r.md`; config `research/step4/configs/vp_roleflip_short_4r.yaml`; JSON `reports/step4-btc-vp-roleflip-short-4r.json`.
- Current best VP research candidate = **VP Role-Flip Short 4R**; v1 RR2 remains documented as the earlier candidate.

- 4R scope probes: short-only +27.54 (chosen); both sides +18.26 (long drags); long-only −9.28; XAUT −5.51. Candidate is **BTC short-only**. Not finalized for live; frozen for paper/forward; no further parameter tuning on same data.

- XAUT 4R probes: short-only −5.51R (n22; dev −10.16, val +4.65); long-only −8.11R (n10); both −13.61R (n32). XAUT role-flip does not work; BTC-only candidate. Candidate is saved as research artifacts (`vp_roleflip_short_4r.yaml`, report, JSON); not a production release/live binding.


## XAUT track — VP-conditioned EMA POC Short (research candidate)

Pure XAUT VP branches failed (role-flip short −5.51, long −8.11, both −13.61; context rejection −37.93; edge fade −25.74; anchor trend −238.6; VAH rejection best +1.00; event-study regime breaks tiny/negative). Survivor = **existing XAUT macro-EMA short candidate (2ATR/3R) + 1h macro VP POC-above filter + micro CVD non-bull filter**:

- final tol .25: full n23 **+16.234R** (gross 24.482, fee 8.248, avg +0.706, win 60.9%, PF 2.29, DD −4.63); dev n20 +10.059 / val n3 +6.175; monthly 5/7 positive; bootstrap 95% CI −0.074..+1.454; at 0.1% fee net +13.48. Strict tol 0: n21 +15.731R.
- Baseline EMA 2ATR/3R n64 +12.75 (avg .199, PF1.27, DD−7.44); VP filter raises avg/PF/DD but reduces n to 21.
- Caveats: n21/val3, 254d down-only sample, short-only, **hybrid VP filter + EMA direction (not pure VP)**; not live-bound; existing XAUT binding unchanged.
- Report: `research/step4/reports/step4-xaut-vp-ema-poc-short.md`; config `research/step4/configs/xaut_vp_ema_poc_short.yaml`; JSON `reports/step4-xaut-vp-ema-poc-short.json`.


## XAUT — VP-Conditioned EMA POC Union Short (current best XAUT candidate)

After v1 (POC-above + CVD non-bull, n23 +16.23), baseline trade inspection found a **union rule**:
- short if **price ≥ POC − 0.25×ATR OR micro CVD == bull**, and **micro volume ratio < 1.0**; baseline EMA 2ATR/3R short-only.
- full **n35 +20.167R** (gross 34.394, fee 14.227, avg +0.576, win 60.0%, PF 1.90, DD −7.63); dev n26 +9.484 / val n9 +10.683; monthly 6/8; bootstrap 95% CI −0.109..+1.241; at 0.1% fee net +15.42.
- Union no volume cap: n42 +13.23; previous v1 n23 +16.23; volume cap is important.
- Caveats: n35/val9, short-only, 254d down-only, hybrid (EMA direction + VP/CVD/volume filter), selection risk, CI lower bound <0; **not live-bound**.
- Report `research/step4/reports/step4-xaut-vp-ema-union-poc-short.md`; config `research/step4/configs/xaut_vp_ema_union_poc_short.yaml`; JSON `reports/step4-xaut-vp-ema-union-poc-short.json`.

- XAUT union+vol ADX30 variant: n38 +20.38R (dev+10.85/val+9.53, PF1.83, DD−7.63, monthly 5/8, bootstrap p≈0.051); n35 max_adx28 candidate retained (PF1.90, monthly 6/8); no live.


## BTC 720d validation (2026-12-20)

Built separate `data_15m_720d/` (69,316 obs; 2024-12-27→2026-12-19) and evaluated frozen configs without tuning.

| strategy/window | n | net R | avg | PF | DD |
|---|---:|---:|---:|---:|---:|
| VP Role-Flip Short 4R. early OOS (2024-12→2025-12) | 36 | **−3.103** | −0.086 | 0.89 | −10.74 |
| VP Role-Flip Short 4R. current 360d | 39 | +27.542 | +0.706 | 2.12 | −10.16 |
| VP Role-Flip Short 4R. full 720d | 75 | +24.439 | +0.326 | 1.46 | −10.74 |
| B0 macro_pullback. early OOS | 14 | **+4.043** | +0.289 | 1.37 | −6.24 |
| B0 macro_pullback. current 360d | 11 | +14.668 | +1.333 | 4.99 | −2.43 |
| B0 macro_pullback. full 720d | 25 | +18.711 | +0.748 | 2.27 | −6.24 |

**Verdict: VP 4R fails earlier OOS** (early net −3.10R; fee 4.41 vs gross 1.30); 720d full positive only from current segment. **B0 passes earlier OOS** and remains more robust. Do not live-bind VP 4R; do not tune on early window. Report: `research/step4/reports/step4-btc-720d-validation.md`.


## VA84 canonical rebuild (2026-12-20)

- VA **0.84** is canonical (observation.yaml, legacy distill configs, vp fallback all 0.84).
- Rebuilt local observations from raw: canonical BTC 34,645 / XAUT 24,414; 720d BTC 69,398; old VA68 observations were archived under `data_15m_va68_obs/` and `data_15m_720d_va68_obs/`; **deleted 2026-12-21 per user request, no backup** (see `docs/notes/data-cleanup-2026-12-21.md`).
- Re-ran frozen configs: B0 360d n11 +14.668, 720d n25 +18.711; VP4R 360d n39 +27.542, 720d n75 +24.439; XAUT n35 +20.167 — identical. 228 tests; config_validate 0/0; no live change.
- micro.vp kept at VA84; levels still uses micro VP zones; no deletion yet; old decision/outcome artifacts not rebuilt.
- Report `research/step4/reports/step4-va84-canonical-rebuild.md`.

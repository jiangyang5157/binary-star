# Main-branch (old Sniper/Binary Star) VP & structure logic — reference extraction

**Read-only research note, 2026-12-20.** Source branch: `main` (HEAD `707958013`, 2026-12-14); `origin/main` slightly older.  
We did **not** copy code into the Step4/15m pipeline. This note records what is useful, what is just reference, and what is already present/absent in our current code.

> Important branch distinction:
> - **`main`** = old **Sniper / Binary Star (LLM classifier-driven)** system.
> - **`develop` before cleanup** = old `vp_structure` → `vp_trend` / `vp_range` (another older VP system; `e05207bab^`).
> - current `develop` = Step4 15m system.
> - Current local `main` does **not** contain `vp_trend`/`vp_range`; those are only in pre-cleanup `develop` history.

## 1. Period / window (old main)

`main:config/strategy_config.yaml`:

```yaml
analysis_window:
  macro_context:
    time_interval: 1h
    lookback_candles: 336       # 14 days
  micro_context:
    time_interval: 15m
    lookback_candles: 192       # 48 hours
```

`main:src/analyzer/market_observer.py` `MarketMetricsRefiner.refine()`:

```python
m_df = self.vp.process_klines(raw.macro_klines)   # 1h
profile = self.vp.calculate_profile(m_df)          # POC / VAH / VAL
nodes = self.vp.find_significant_nodes(profile, atr=atr_macro)
```

- **VP terrain = macro 1h × 336 bars = 14d rolling VP.**
- **micro 15m × 192 bars = 48h** is used for micro ATR, CVD, volatility expansion, liquidation clusters.
- Sniper pulses every **2 minutes** (`pulse_interval_minutes: 2.0`); that is the gate scan cadence, not the VP window.
- `volume_profile_value_area_width: 0.84` → **84% value area** (comment says standard 70%; old main actually used 84%).
- `resolution_bins=300` (fixed internal resolution); HVN/LVN: max 3 nodes, HVN threshold 0.15, LVN threshold 0.05, min node gap 1.2 ATR.
- Old `vp_range`/`vp_trend` on pre-cleanup develop were different (15m micro / 1h macro or earlier 1h/4h brief). Do not conflate.

### For our architecture

Do **not** hardcode 1h/15m or 336/192; use the same philosophy as our `profile.windows` and bar counts:

```text
macro_bars = profile.windows.macro_hours * 60 / profile.macro_minutes
micro_bars = profile.windows.micro_hours * 60 / profile.micro_minutes
vp_source = macro / micro (configurable; old main: macro)
```

Current 15m profile: `micro_hours=60 → 240×15m`, `macro_hours=336 → 336×1h`. Old main micro was 48h=192 bars; if matching old main, use 192 micro bars and macro 336. The important record is the **bar-count derivation**, not fixed intervals.

## 2. VP engine — already in our codebase

`git diff main -- src/analyzer/volume_profile.py` is **empty**: current `src/analyzer/volume_profile.py` is the same engine old main used. Our current `vp.py` builds on it and adds zone/touch/hold/break summaries.

### Main formulas (also current `volume_profile.py`)

- **Range-based volume allocation**: for each bar, price bins covered by `[low, high]`; each bin gets `volume / num_covered` (avoids wick cut-off), `np.add.at`.
- **POC** = bin with max volume.
- **Contiguous value area**: start at POC; expand one bin at a time toward the side with more volume, looking 2 bins ahead for smoothing (`vol_above` vs `vol_below` = sums of next/prev 2 bins), until `target_va_vol = total * value_area_ratio`; VAH = upper edge of highest VA bin; VAL = lower edge of lowest VA bin.
- **HVN/LVN**: `scipy.signal.find_peaks` on profile with prominence/distance derived from `max_volume * threshold` and `atr * min_node_gap_atr`; top `max_volume_node_count`; returns price/strength/vacuum_score.
- Main's **value area width was 84%**, ours is **68%** (`config/observation.yaml`). This is a real difference; 84% makes VA wider/farther boundaries, 68% narrower. Testable, not silently change.

### “Support / resistance bands” — what main actually has

Main does **not** compute per-level band width/touches/holds/breaks. It has:

| main object | what it is | usable? |
|---|---|---|
| VAH / VAL | **value-area band edges** (VA is the band; `volume_span_atr` = width/ATR) | already current (`vp.vah/val`, `va_width_atr`) |
| POC | point fair-value axis | current |
| HVN / LVN nodes | **point levels** (price + strength/vacuum score); `anchors_above/below` take nearest 3 | current `vp.hvn/lvn/zones` is richer |
| liquidation clusters | point prices in geometry; chart draws heat bands with height `atr × liquidation_cluster_atr_multiplier` (visual only) | potential future feature; we have no full liquidation data |
| proximity thresholds | `vah_val_atr: 1.20`, `liq_atr: 0.40` in sniper gate; not band width | reference for gates |
| geometry anchor/target | nearest anchors + VAH/VAL / first opposite anchor | **useful model to compare** |

So: **no hidden S/R band formula to port from main**. Current observation's `vp.zones` (`width_atr`, `touches`, `holds`, `breaks`) and `levels` merged zones are already more advanced than main. Main's useful part is **anchor/target ordering + geometry constraints**, not band width.

## 3. Deterministic geometry (the genuinely useful part)

`main:src/analyzer/geometry_builder.py` is explicitly documented as deterministic, no LLM, no free text; every number is a pure function of inputs. Key rules:

- **Anchors/targets**
  - `targets(BULLISH)` = sorted `[VAH] + anchors_above` **above current price**, nearest first.
  - `targets(BEARISH)` = sorted `[VAL] + anchors_below` **below current price**, nearest first (descending).
  - entry anchors: POC if on entry side; HVN/LVN anchors; liquidation clusters; nearest same-side.
- **pullback / dle_mean_reversion**
  - entry = nearest same-side anchor; **limit** entry.
  - `stop = entry ∓ structural_buffer_atr × atr_macro` (0.75 ATR; `stop_loss_buffer_min` 1.5 ATR is a risk guard elsewhere).
  - `tp = targets[0]`.
  - entry distance ≤ `max_entry_distance_atr` (1.2 ATR); else if trend is strong → market + kinetic shield, else HOLD.
  - risk-first: stop is derived before target; target must satisfy `min_rr`; no target invented.
  - `min_rr_ranging=1.0`, `min_rr_trending=1.2`, chaos discount 0.35.
- **hit_and_run**
  - liquidation cluster entry if exists; else market/kinetic; stop 0.5 ATR in chaos.
- **kinetic shield**
  - fallback entry = current price; stop buffer = `max(1.0, structural_buffer_atr)` × ATR.
- **Removed templates** (explicit comments):
  - `liquidity_hunt` (breakout above VAH / below VAL violates limit-order physics),
  - `momentum` (market + kinetic chased move, 9:1 stop-out; 10% win over 84 samples),
  - `sweep_and_fade` (0/15 TP).
- **Order physics**: long limit entry ≤ current price and `SL < entry < TP`; short mirror; otherwise reject.

Why this matters: user memory of “orders符合 VP / SL/TP准确” is explained by **this deterministic anchor/target/SL layer**, not by the LLM guessing prices.

### Useful to adapt (reference, not automatic)

- **anchor→target ordering** and **risk-first / max-entry-distance / min-RR / physics guards**.
- **fallback chain** (nearest anchor → liquidation cluster → market+kinetic) — but note old main comments were tuned on futures-era data; not proven on our 15m spot-margin.
- **rejection of unphysical deep limits** and **no invented targets**.
- Do **not** copy `min_rr`/buffer values by default; re-test on 15m with our fee/R semantics.
- Main `structural_buffer_atr=0.75`/max distance 1.2 are *old main* values; our current observation uses `value_area_ratio 0.68`, different windows.

## 4. LLM vs deterministic boundary (important architectural takeaway)

`main:README.md` / `docs/architecture.md`:

- LLM = **classifier only**; outputs `{direction, template, thesis}`; prompt forbids prices/size.
- Templates: `pullback`, `dle_mean_reversion`, `hit_and_run`, `none`; prompt rules:
  - `IS_CHAOS` → only `hit_and_run`;
  - `IS_SQUEEZING` → only `dle_mean_reversion`;
  - `pullback` requires `IS_TREND`;
  - don't fight strong CVD; missing/contradictory → NEUTRAL.
- **LLM is still the black-box/discretionary part for direction & template.** VP/geometry doesn't choose direction.
- The deterministic layers:
  - `geometry_builder` (entry/TP/SL/RR),
  - `veto_chain` (V1 data → V2 geometry → V3 CVD flow → V4 max entry distance → V5 regime/template energy),
  - `MathFactChecker` (SL shield / RR / structural armor / holding-time; blocking),
  - `confidence_calculator` (RR quality 45, anchor/shield 30, data 15, temporal 10).
- `main` is **not** a 0-LLM VP rule set; its Sniper signal stack/gate is also separate from LLM.

**For us:** 0-LLM VP research needs its own explicit direction rules; the main branch is useful as a **geometry/quality-gate reference**, not as a source of a proven VP entry edge.

## 5. Other main logic worth recording (reference-only)

- **Sizing**: cost-aware risk formula `qty = risk_usdt / (|entry − sl| + 2 × taker_fee_rate × entry)`; matches our `risk_unit` concept (we should keep fee in R denominator; this is why tight structural stops have high feeR).
- **Liquidation estimator / clusters** (`src/analyzer/liquidation_estimator.py`, `sentiment_signals.liquidation_clusters`): point clusters from taker/volume/OI; chart heat bands; potential future VP target/anchor input; **we don't have the full data currently**; reference only.
- **Sniper signal stack** (10 detectors / 7 sources, confluence + regime gate; `proximity.vah_val_atr=1.2`, `liq_atr=0.4`; frozen thresholds from 2026-09-18 A/B): reference only; do not port thresholds as proof.
- **Guardian / order management** (`order_executor.py`): OTOCO limit entry, synthetic OCO, partial/exit ladder, breakeven at rr 1.4, trailing; useful for future VP execution; **not current** (we are fixed OCO one-position; no partial/trailing).
- **Audit/forensics** (`audit_assembler.py`, `audit_controller.py`, `global_config`): MAE tiering, near-miss proximity, slippage model, temporal holding checks; useful for quality diagnostics (MAE / MFE / near-miss) later; reference only.
- **Temporal holding / velocity** (`temporal_parameters`, `max_holding_hours=72`): reference; our research uses explicit timeout 48h (audit horizon), not live time-stop.

## 6. What I would actually reuse / test for our VP

Priority order:

1. **Macro 1h × 336 (14d) VP as terrain** — current `timeframes.macro.vp` exists and we have **not tested it** as boundary in VP V1/V2. Old main's "VP" memory corresponds to this, not prior-day 24h.
2. **84% vs 68% value area** — old main used 84%; our observations use 68%; needs a separate recomputation/test, not a silent config change.
3. **Anchor/target ordering** (POC/HVN/LVN/liquidation → VAH/VAL/next anchor), risk-first SL with ATR buffer, max entry distance, min RR, physics; use as **hand-designed 0-LLM rules**; do not claim old main's LLM direction.
4. **Limit entry at anchor** (old main geometry generally limit; market only for kinetic fallback); our new limit support makes this testable.
5. **RANGE/regime restriction** and CVD/flow veto as **ablation filters**, not assumed.
6. **Veto/math/confidence structure** as a quality checklist: data → geometry → flow → distance → regime; don't port thresholds blindly.
7. **Liquidation clusters / MAE / exit ladder** as future reference; not first.

## 7. What is NOT worth porting

- Old main's **LLM classifier direction/template** (black-box; 0-LLM research needs explicit direction edge).
- Old **Sniper gate thresholds** (`trigger_threshold`, `min_sources`, etc) — frozen for old system, not validated on Spot Margin 15m; reference only.
- Old **partial/exit ladder/breakeven/trailing** into research v1 — execution unsupported; only revisit if entry edge is proven.
- **Liquidation heat-band widths** (`atr × multiplier`) — chart visuals, not geometry; don't use as S/R band without proof.
- **main's 84%/window values copied blindly** — parameter test needed.

## 7b. 用户补充的 VP 设计参考（未直接采纳，供后续实验）

- **15m VP 边界回归**：未来 POC 部分止盈（research 可先全 TP）；剩余移动止损或者放在 VP 远端。当前 research 只测全 TP（POC/对侧/RR），未实现 partial/trailing。
- **15m VP 边界被趋势打穿**：原阻力/支撑 → 支撑/阻力；考虑回踩确认（可能难实现）。已在 `main_vp.py` 用 15m 状态机做简版 `flip_retest` 研究；见 `main-vp-research.md`。
- **带状 SL**：VP 边界支撑/阻力用带状远端或带平均值，配合 ATR 作为 SL；TP 提前，SL 是 buffer。已做 band far/avg 对比；结果见研究文档。
- **周期**：micro 15m 足够；**不引入 5m**（太复杂，价值不大）。
- **VA 参数**：即使像 84/86 这种和 timeframe 无关的值也放 config；所有 timeframe 相关的窗口用 profile 的 macro/micro bar count 推导，不写死。

## 7c. PNG 与 VP period 的关系

- 旧 main：PNG 和 VP 同源 —— `MarketObserver` 用同一份 `raw.macro_klines` / `raw.micro_klines` 计算 VP 和生成 macro/micro PNG；macro PNG 是 336×1h，micro PNG 是 192×15m、叠加同一份 macro VP。**没有独立的“PNG period”。**
- 当前 Step4：没有 active PNG/LLM read，Observation JSON 是唯一输入；因此当前不存在 PNG/VP 不一致问题。
- 如果以后重新引入 PNG/LLM 视觉 read：PNG 应只是同一 Observation 的渲染；VP overlay 使用与策略一致的 profile 窗口/VA/节点配置；不要单独固定 PNG period。若 VA 要切 84/86，应改 observation 配置/new version，让 PNG/策略一起跟随。

## 8. Sources (main branch)

Use `git show main:<path>`; main commit `707958013`:

- `config/strategy_config.yaml` — `analysis_window`, `topography_parameters`, `risk_management`
- `config/global_config.yaml` — `proximity`, `sniper`, `trade_management`, `guardian`
- `src/analyzer/market_observer.py` — `MarketMetricsRefiner.refine`, `_refine_topography`, `_derive_anchors`
- `src/analyzer/volume_profile.py` — range-based distribution, contiguous VA, node finder (same as current develop file)
- `src/analyzer/geometry_builder.py` — anchors/targets/geometry/limits
- `src/analyzer/veto_chain.py`, `math_fact_checker.py`, `confidence_calculator.py`
- `config/prompts/classifier.md` — LLM role/templates/no-price rule
- `docs/architecture.md` — full deterministic pipeline, gate, veto, order management
- `src/agent/order_executor.py` — OTOCO / Guardian / exit ladder
- `src/analyzer/liquidation_estimator.py`, `chart_generator.py` — liquidation clusters/bands
- `src/analyzer/market_regime.py`, `src/sniper/trigger.py` — regime/signal stack/proximity

**Status:** recorded only; no production code changed. Current B0/live unchanged; current tests 228 pass.

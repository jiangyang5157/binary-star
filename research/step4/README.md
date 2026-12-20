> **Historical archive only (status 2026-12-21):** Step4 is retained as read-only research evidence. Current live-bound assets are BTC Trend Pullback Limit + XAUT Trend Pullback Short / VAL Reclaim Long (see root README and `research/step5/`, `research/step6/`). Old VA68/partial data and Step4 live artifacts were deleted 2026-12-21; old releases remain for rollback reference only.

# research/step4 — Step4 策略研究归档（2026-12-19）

> **不是主 workflow**。主线只读 `config/strategy_decision.yaml` + `config/strategies/ema_adx_band_btc_v1.yaml` + 最终模块；这里保留研究证据/失败变体/配置/审计，未来调试或审计用，**不删除**。

## 当前 FINAL candidate（2026-12-19；tag `step4-btc-v1`）

- **strategy**: `ema_adx_band`；**release**: `ema_adx_band_btc_v1`；**BTC-only**。
- 规则：EMA 8/21 新鲜交叉（age≤4）+ macro alignment 同向 + price 在 EMA55 同侧 + **micro ADX 28–30** + ATR 2.5 stop + 2R target + market next-open；固定 SL/TP；read_mode=none；无 trailing。
- 720d BTC：30 closed / win 63.3% / net **+19.629R** / PF 2.53 / worst −1.34 / maxDD −2.49；old +13.248R / new +6.381R；audit 全通过；fill 100% / signal fill 88.2%。
- 报告：`reports/step4-strategy-research-report.md` §6；final audit `reports/step4-audit-btc-v1-final.md`；主线摘要 `docs/notes/step4-btc-v1.md`；tag `step4-btc-v1`。
- 状态：**FINAL research candidate**（参数/配置/审计/归档冻结）；forward/实盘未做；XAUT 下一 track，未绑定。
- **未 finalize full Step4**：30 trades / val 2 / BTC-only / 无 forward/execution；这是 candidate v1，不是实盘承诺；XAUT 后面单独研究。

## 目录

- `base/strategy_decision.vp_regime.yaml`：研究用的原始 flat base（vp_regime 配置；历史研究 runner 的 base）。
- `configs/`：所有研究 variant YAML（vp_regime rounds、ema_trend rounds 1–7、squeeze rounds、ADX cap、side ablation 等）。
- `reports/`：baseline / round / 360d / 720d / audit / data-audit / research-log / research-plan / audit-tooling / 早期 step4 read A/B 等（含 JSON/CSV）。
- 旧 `vp_regime` / `squeeze_breakout` / `ema_trend` 其他版本：代码模块保留为 research/非默认；主线不注册。XAUT 只绑定自己的 `ema_macro_trend_xaut_v1`。

## 复现 / 继续研究

```bash
# 最终 720d BTC 候选（0 LLM）
DATA_ROOT=data_720 python3 -m src.stages.strategy_decision BTC --ts 1796052600000 --no-write
DATA_ROOT=data_720 python3 scripts/step4_research.py --root data_720 --symbols BTCUSDT \
  --variants research/step4/configs/ema_trend_round7_adxcap.yaml \
  --out /tmp/check.md
# 审计
DATA_ROOT=data_720 python3 scripts/step4_strategy_audit.py --root data_720 --symbols BTCUSDT \
  --variants research/step4/configs/ema_trend_round7_adxcap.yaml --variant-id ema_adx28_30_atr2p5 \
  --split full --out /tmp/audit.md
```

## 说明

- `old/new`：old = ts<1766361600000（2025-12-22，独立更早 360d）；new = 原 360d 区间；两者都正。
- Step3（observation_read v1.2）保留 frozen 可选；`ema_adx_band_btc_v1` `read_support:[none]`，主线不会调用；`read_mode: required` 会被拒绝（release 不支持）。未来 context/风险用法需新 `optional_context` + 独立 A/B。
- **2026-12-20：canonical 已切到 15m `data_15m/` + `15m_1h_m15`；旧 30m `data/` 已删除（raw 15m/1h 移入 data_15m；旧日志归档 `archive/logs-30m-20261220/`）。** 以下 30m 研究报告保留为 historical baseline。
- **2026-12-19 tidy**：`data_360/`、`data_720/`、`data_xaut_1h4h/`、旧 `research/step4/data_180/` 已删除（报告保留）；Step3 119 reads 归档 `research/step4/archive/step3_reads_180d/`。历史报告命令中的已删根不可再运行；canonical `data/` 包含对应数据。当前 review 见 `docs/notes/step1-4-review-2026-12-19.md`。
- **Post-trade outcome audit（2026-12-19）**：独立 `portfolio_outcome_audit` stage 消费 `portfolio_decision.selected`/single `strategy_decision` + 未来 raw → resolved tp/sl outcome；`basis=selected_decision,counterfactual=true`；报告 `reports/step4-portfolio-outcome-audit.md`；不动 order management/live/dashboard。
- **Multi-strategy portfolio（phase 1/2，2026-12-19）**：`symbols.<SYM>.strategies: [...]` + 显式 priority + `portfolio:{max_positions:1,selection:priority}`；`portfolio.py` one-symbol-one-order research simulator；**phase 2：`portfolio_decision` 无状态 stage 输出（candidates + selected + suppressed_by_priority；无 busy/owner）**；`scripts/step4_portfolio_research.py`；报告 `reports/step4-portfolio-phase1.md` / `step4-portfolio-phase2.md`；order management/live/dashboard 尚未接。
- **Trailing overlay 调研（2026-12-19）**：见 `reports/step4-trailing-report.md`；round1 早激活全差；round2 到 +2R + floor/no-TP 全期变好但 old 变差（gap-through 修正后）→ **不采用 trailing，保持 v1 fixed SL/TP；不创建 v1.1 主 release**。trailing 配置保留在 `configs/ema_adx_band_trailing_round1/2.yaml`。
- **配置默认**：`config/strategy_decision.yaml` 的 `defaults.exit_overlay: {mode: none}`；BTC binding **不 override** → resolved none；主 stage 对 non-none 报错（research only）；未来 XAUT 再按 symbol override。

- **Grid 15m pilot（2026-12-19）**：`decision_micro_bars` 可配置；独立 `data_15m/` + profile `15m_1h_m15`；30d 30m vs 15m 对比：`research/step4/reports/step4-grid15m-v1-pilot.md` / `research/step4/grid15m/`。15m ≈ 2× 交易/费用/回撤、per-trade edge 不变；**live 默认仍 30m**；full 15m revalidation 未做。

## 2026-12-20 — BTC 15m macro pullback candidate

- `research/step4/reports/step4-btc-macro-pullback-v1.md` — new 15m BTC candidate (`macro_pullback_btc_v1`), researched on full 360d observations; **not live-bound**; old `ema_adx_band_btc_v1` remains current binding.
- 48h live-audit semantics (fee 0.075%/side BNB): full n=11, net +14.67R, avg +1.33R, PF 4.99, maxDD -2.43R; dev +7.25R / val +7.42R; old 0.1%: +13.89R; old strategy on 15m baseline +0.80R. Small sample / research only.

## 2026-12-20 — checklist ablation (negative / no replacement)

- `research/step4/reports/step4-btc-pullback-checklist-ablation.md`: tested EMA8/21/55 + intraday VWAP + EMA8–21 pullback/rejection/volume checklist vs `macro_pullback_btc_v1` (B0).
- Verdict: **B0 remains the quality winner** (full 360d: n=11, net +14.67R at 0.075% BNB fee, avg +1.33R, PF 4.99, DD -2.43R; at old 0.1%: +13.89R). Checklist simplified variant C3 (rejection+volume<0.6, 3ATR/3R) has more fills (n=140, net +39.60R) but fails quality: avg +0.28R, PF 1.43, DD -19.75R, fee/gross 45.5%; research-only, not live-bound.
- VWAP/macro slope/micro fanning did not add value; micro EMA8–21 zone alone is noisy; rejection+volume helped but narrow and low quality. Structural SL/2R worse; fixed 3ATR/4R best for B0. Partial/trailing not tested (not supported by live OCO).

## 2026-12-20 — VP value-edge rejection v1 (tailored scenario 1; negative)

- `research/step4/reports/step4-btc-vp-value-rejection-v1.md`: 15m adaptation, prior-day VAH/VAL edge rejection, market entry, structural SL, fixed TP, 48h timeout, existing observation fields only.
- **No quality candidate**: unfiltered families lose heavily; best filtered rows have n=7–88 with avg 0.07–0.85R and/or fail val; B0 remains quality winner. No new release/binding; no partial/trailing/add; scenario 2 (LVN break/retest) not yet tested.

## 2026-12-20 — VP scenario 2 LVN breakout/retest (negative)

- `research/step4/reports/step4-btc-vp-lvn-breakout-v1.md`: prior-day VAH/VAL breakout + volume + retest/rejection, market entry, structural SL, next-HVN/fixed TP. No unfiltered or filtered variant passes quality; B0 remains. Scenario 1 + 2 both fail as fixed-exit 15m tailored versions; no new release/binding. `accept_bars` 1/2 were identical in implementation; not a separate evidence claim.

## 2026-12-20 — reusable research harness

- `scripts/research_audit.py` + `src/pipeline/strategy_decision/research.py` + `outcome_audit.simulate_selected`：统一 one-position、显式 timeout（默认 48h）、dev/val/full、MD/JSON/CSV；`--sequence-strategy path.py:function` 支持 stateful research 策略（VP scenario adapters 在 `strategies/vp_scenarios.py`）。
- `docs/notes/research-harness.md`；回归：B0 48h n11 +14.67R（fee 0.075% BNB；dev/val 一致）；VP1 n570 -406.4R（旧临时 n569 -405.2R，一笔边缘差异）；VP2 n273 -94.26R 精确一致。
- 新研究优先走 `research_audit.py`；旧 `step4_strategy_audit.py` 仍保留做分组/完整性/旧研究；最终 candidate 仍需 paper replay + actual audit；stateful 生产/live 状态问题仍未解决。

## 2026-12-20 — main-branch old LLM VP reference

- `docs/notes/main-branch-vp-reference.md`：old main Sniper/Binary Star VP = **macro 1h × 336 (14d)**, micro 15m × 192 (48h) aux; VA **84%**; POC/VAH/VAL + HVN/LVN anchors; LLM only direction/template; geometry/veto/risk/OTOCO deterministic. Useful reference: anchor→target ordering, risk-first geometry, max-entry/min-RR/physics, limit entry, veto/quality structure. Not adopted; current B0/live unchanged.

## 2026-12-20 — macro-VP 0-LLM research

- `research/step4/strategies/main_vp.py` + `research/step4/configs/main_vp_*.yaml`：old-main-inspired macro VP (bar count from profile, config VA 84/86%, band/SL, POC/opp/RR, flip-retest, anchor); 15m only; no 5m.
- 结果：`docs/notes/main-vp-research.md` + `reports/main-vp-*.json`。Edge fade 84/86 gross negative; ADX/range filters no; flip-retest gross +15.4R but fee 36.9 / dev −25.1 / full −21.4; anchor trend gross +13.9 but fee 192; all fail quality, B0/live unchanged.
- PNG: current Step4 no active PNG/read; old main PNG was same macro observation window; if reintroduced, use same observation/VP config, not separate period.

- 追加诊断：tight structural stop（~1 ATR risk）导致 feeR ~0.28–0.48/trade；widen stop（2.25–2.5 ATR）后 edge fade gross −20→+8R、flip net −21.4→−6.9R、feeR 降低、win 提升——但仍净负（flip 宽止损仅接近 breakeven：dev −12.4 / val +5.5）。不是“太复杂”，是 entry edge 薄 + stop/fee 几何；宽止损测试见 `main-vp-*_wide/widestop/rr15*.json`。

- 追加 conditional selector test：`mode: context`（1h POC/HVN/LVN/swing 带 + 15m rejection + RANGE/trend pullback + 2 ATR buffer + TP POC/next HVN/opp）。POC: n78 gross −1.95 / fee 10.38 / net −12.32 (dev −8.8, val −3.5)；next HVN gross ≈0 / net −20.5；opp 更差。条件选择比固定 fade gross 改善（−20→−2）但仍无净 edge；rejection 分支只到 gross 打平，fee 仍杀。

## 2026-12-20 — VP Role-Flip Short v1 (research candidate)

- 条件选择器 → 趋势 role-flip：1h macro VP VAL breakdown + 1h bear regime + 15m retest + micro CVD/volume 确认；short-only BTC；SL=band far + 1.0 ATR (≈VAL+1.25ATR)；TP=2R；48h。
- full **n42, net +14.182R** (gross +20.455, fee 6.273, avg +0.338, win 52.4%, PF 1.64, DD −10.02); dev +10.205 (n31) / val +3.977 (n11); monthly 7/12 positive。
- 限制：long side 失败；XAUT 同配置 −2.61R；short-only/regime-specific；selection risk；**非 live-bound**；B0 仍 risk-adjusted leader。
- 报告 `reports/step4-btc-vp-roleflip-short-v1.md`；config `configs/vp_roleflip_short_v1.yaml`；JSON `reports/step4-btc-vp-roleflip-short-v1.json`。

## 2026-12-20 — VP Role-Flip Short 4R (current best VP candidate)

- Same setup as v1, **TP 4R** (config `vp_roleflip_short_4r.yaml`): full **n39 net +27.54R** (gross 33.25, fee 5.71, avg +0.706, win 43.6%, PF 2.12, DD −10.16); dev +22.28 / val +5.26; bootstrap 95% CI +0.01..+1.42; monthly 7/12; Q3 −7.80. 4R robust flags vs EMA; 5R worse (14.33).
- Limits: short-only BTC; long side negative; XAUT 4R −5.51; range fade/joint failed; selection risk; **not live-bound**; B0 remains lower-DD leader (B0 +14.67R/DD−2.43 vs VP +27.54R/DD−10.16).
- Report `reports/step4-btc-vp-roleflip-short-4r.md`; config `configs/vp_roleflip_short_4r.yaml`; JSON `reports/step4-btc-vp-roleflip-short-4r.json`. **Current best VP candidate = 4R**; v1 RR2 remains historical.

## 2026-12-20 — XAUT VP-conditioned EMA POC Short (research candidate)

- Pure XAUT VP branches failed; survivor is existing XAUT macro-EMA short candidate (2ATR/3R) + 1h macro VP POC-above filter + micro CVD non-bull filter; market next open; 48h; 0.075% fee.
- final tol .25: full n23 **+16.234R** (gross 24.48, fee 8.25, avg +0.706, win 60.9%, PF 2.29, DD −4.63); dev n20 +10.06 / val n3 +6.18; monthly 5/7; strict tol0 n21 +15.73. n23/val3 too small, short-only, hybrid not pure VP; **not live-bound**.
- Report `reports/step4-xaut-vp-ema-poc-short.md`; config `configs/xaut_vp_ema_poc_short.yaml`; JSON `reports/step4-xaut-vp-ema-poc-short.json`.

## 2026-12-20 — XAUT VP-Conditioned EMA POC Union Short (current best XAUT)

- EMA baseline 2ATR/3R short-only + **VP POC/CVD union** (price ≥ POC−0.25ATR OR CVD bull) + volume<1.0; full n35 +20.167R (avg .576, PF1.90, DD−7.63), dev n26 +9.48 / val n9 +10.68; monthly 6/8; bootstrap CI −0.109..+1.241; at 0.1% fee +15.42.
- n35/val9, short-only, 254d down, hybrid; selection risk; not live. Previous n23 v1 +16.23; baseline EMA n64 +12.75.
- Report `reports/step4-xaut-vp-ema-union-poc-short.md`; config `configs/xaut_vp_ema_union_poc_short.yaml`; JSON `reports/step4-xaut-vp-ema-union-poc-short.json`.

## 2026-12-20 — BTC 720d validation (early OOS)

- Separate root `data_15m_720d/`; 69,316 obs 2024-12-27→2026-12-19; no tuning; fixed configs.
- **VP Role-Flip Short 4R early OOS: n36 net −3.103R** (gross 1.30, fee 4.41, PF0.89, DD−10.74); current +27.54; full 720d +24.44. **Fails earlier OOS** — period-specific; do not live-bind.
- **B0 early OOS: n14 +4.043R** (PF1.37, DD−6.24); current +14.67; full 720d +18.71. B0 remains robust leader.
- Report `reports/step4-btc-720d-validation.md`; JSON `reports/step4-btc-720d-{vp4r,b0}.json`.

## 2026-12-20 — Observation snapshot PNG sample

- `scripts/obs_snapshot_png.py` renders a research snapshot from an Observation (1h macro VP + 15m micro structure, EMA, VP/HVN/LVN, prior-day, S/R bands, volume, footer).
- Sample: `reports/snapshots/obs_snapshot_btc_20261219.png` (BTCUSDT latest observation; current observation macro VP VA 68%).
- Research VP candidates currently recompute macro VP at VA84; snapshot uses current Observation VA68; if VA84 is adopted for strategy, regenerate snapshot with same research VP/observation config.

- 2026-12-20: added workflow-consistent **separate** layout (`--layout separate`): `reports/snapshots/obs_macro_1h_BTCUSDT_20261219.png` (1h×336=14d) + `obs_micro_15m_BTCUSDT_20261219.png` (15m×240=60h); generated from the actual Observation `/window`; combined sample remains optional overview. Current Step4 workflow itself has no active PNG/read stage; these are visualization only.

- 2026-12-20: `config/observation.yaml volume_profile.value_area_ratio` set **0.68 → 0.84** (old-main-compatible VA). Snapshot generator recomputes macro VP from raw at this ratio (default 84); updated images show VA84: VAH 48,321.4 / VAL 42,858.6 / POC 47,565.6. **Existing observation artifacts were built at 68% and are not rebuilt yet**; BTC roleflip recomputes raw VA84, XAUT hybrid uses POC (unchanged), B0 no VP; old VP fields in artifacts remain 68 until rebuild. No live change.

## 2026-12-20 — VA84 canonical rebuild

- Decision: VA84 canonical (no 0.68). Config: observation.yaml/distill/vp fallback = 0.84.
- Rebuilt local observations: canonical BTC 34,645; XAUT 24,414; 720d BTC 69,398; current profile hash f11b69b2fe8d. Old VA68 archived under `data_15m_va68_obs/` + `data_15m_720d_va68_obs/`; **deleted 2026-12-21 per user request, no backup**; raw not refetched.
- Verified identical results: B0 360d n11 +14.668 / 720d n25 +18.711; VP4R 360d n39 +27.542 / 720d n75 +24.439; XAUT n35 +20.167. 228 tests; config_validate 0/0. No live change.
- `micro.vp` kept at VA84; levels still uses micro VP zones; one-VP cleanup separate. Old decision/outcome artifacts not rebuilt.
- Report `reports/step4-va84-canonical-rebuild.md`.

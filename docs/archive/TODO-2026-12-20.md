# TODO — BinaryStar（2026-12-20）

> 当前阶段：**0-LLM 链路已落地** — Step1–4 research/decision plane + execution core + Binance Spot Margin live（Live A / multi-symbol）+ 只读 dashboard。**真实 canary / forward validation 尚未开始**；228 tests（以 `pytest --collect-only` 为准）。
> 当前设计：[`docs/notes/live-a-design.md`](docs/notes/live-a-design.md) · [`multi-symbol-live.md`](docs/notes/multi-symbol-live.md) · [`order-management-architecture.md`](docs/notes/order-management-architecture.md) · [`logging-design.md`](docs/notes/logging-design.md) · [`performance-metrics.md`](docs/notes/performance-metrics.md)。
> 历史记录（已归档状态，不要再当当前行为）：[`step1-4-review-2026-12-19.md`](docs/notes/step1-4-review-2026-12-19.md)、[`execution-actual-v1.md`](docs/notes/execution-actual-v1.md)、[`dashboard-10-roadmap.md`](docs/notes/dashboard-10-roadmap.md)、[`legacy-cleanup-audit-2026-12-19.md`](docs/notes/legacy-cleanup-audit-2026-12-19.md)。

## P0 — 真实 live 前 / forward validation

- [ ] **Live P1 / forward validation**：启动后累积 ≥30–50 actual closed（不是启动前 gate）；真实账户 canary 先小仓；当前 0 笔 real actual closed。
- [ ] **Margin borrow interest + BNB fee 记账**：Spot Margin Cross 借币利息、BNB 抵扣手续费尚未进入 actual audit / R；actual PnL 可能低于 counterfactual。先补采集/记账与展示，再评估是否进 R。
- [ ] **Limit order real canary（2026-12-20 新）**：workflow 已支持 `market+limit`（策略按 intent 选 type；release `order_types`/`default_order_type`；Paper/Binance/runner/audit/dashboard 已改；224 tests）。**真实 Binance margin limit + cancel + partial-fill + OCO 尚未 canary**；先 paper，再由用户手动小仓确认。
- [ ] **Pending cancel race / orphan fill reconcile**：market/limit 的 cancel 后若发现 position 会按实际 fill 记账并 protect；启动 unfilled pending 会 cancel + `restart_pending_cleanup`；但真实 Binance 的 cancel/fill 竞态仍未 canary。
- [ ] **VP 新策略**：`vp_regime` 仅历史参考，不复用/不绑定；limit workflow 已就绪。**2026-12-20：scenario 1（prior-day VAH/VAL rejection）与 scenario 2（LVN breakout/retest）均未通过 quality gate**；见 `research/step4/reports/step4-btc-vp-value-rejection-v1.md`、`step4-btc-vp-lvn-breakout-v1.md`。暂停 VP 固定 OCO 方向；仅在有新数据/新假设时 revisit；B0 保持。
- [ ] **退出/fill 记账准确性**：以 exchange truth 记录 exit price/fee（API 错误不写 fallback price/fee）；继续补 fake tests + canary 验证真实 `margin_my_trades` / OCO 状态 / 实际滑点。
- [ ] **Multi-release 真实 priority**：当前每 symbol 仅 1 个 release；用第二 release（可用研究 release）跑真实 `portfolio_decision`/`priority`/suppressed 对照；dashboard 不做 live 拖拽 priority。
- [x] **15m unified（2026-12-20）**：canonical `data/live_fut_15m/` + `15m_1h_m15`；live/research 同一 15m grid；旧 30m `data/` 已删；360d BTC/XAUT 数据已建。BTC 新 candidate `macro_pullback_btc_v1`（research，未 live-bound）见 `research/step4/reports/step4-btc-macro-pullback-v1.md`。
- [ ] **Forward/paper validation（策略）**：BTC / XAUT v1 都只是 research candidate；n 小、XAUT short-only 且只有 9 个月下行样本；先 paper/forward，不直接重仓实盘。

## P1 — 产品化

- [ ] **Evolution**：用 resolved **actual** outcome audit 训练/评估；selected counterfactual 只能作对照，不要混。
- [ ] **Step1–4 统一 orchestrator**：目前各 stage 独立 CLI（history → observation → strategy_decision → outcome audit）；live loop 串 history→observation→decision；如需离线全链路批量编排再补。
- [ ] **Server-side pagination**：`/api/logs?limit=5000` 仍是最近 5000 条（24h 筛选在客户端）；日志量增长后再做。
- [ ] **可选浏览器自动化 regression**：当前 dashboard 已做手工/Playwright QA；补可复跑的 UI smoke 可选。

## P2 — 技术债 / 清理

- [ ] **可选数据清理**：`data/live_fut_15m/`（416M，15m pilot 研究根；历史 raw 为 `data/` symlink，observation 可重建）去留由 owner 决定；`research/step4/archive/step3_reads_180d/` **已删**，不再存在；canonical `data/` **不删**。
- [ ] **文档残留**：`docs/notes` 中带历史 banner 的文档可按需移入 `docs/archive/legacy-2026-12/notes/`；`docs/notes/evidence/dashboard-v2/` 是旧 UI 截图（历史证据）。
- [ ] **代码注释/死代码**：`app.css` 中 Run/Evolution/Sniper/LLM 等已无页面使用的样式（约 160/253 class 无引用）；`store/paths.py`、`store/artifacts.py` 中 feature/read/decision/audit/patch/advice 等旧 helper；`run_log.py` 旧 component 列表；`profile.py` 仍保留 `read.mode`/`prompt_path` 校验。删除前需确认无测试/调用（**不要改 `key_era: profile` 的 profile 身份字段**，会影响 hash/keys）。
- [ ] **`.git` 历史压缩（可选）**：已 untrack 大文件（tracked 510），但历史 commit 仍含大文件（`du -sh .git` ~517M）；如需干净 clone，用 `git filter-repo` 清历史并更新 tags——谨慎、需 owner 明确同意。
- [ ] **`pyproject.toml` 依赖**：`openai` / `mplfinance` / `matplotlib` 已无 import；`scipy` 仍被 `analyzer/volume_profile.py` 使用，不要删。
- [ ] `scripts/archive_raw.py` / 前向采集计划（如果恢复 forward；文件当前不存在，仅计划）。
- [ ] 旧文档（`docs/archive/legacy-2026-12/`）只读；不要恢复旧架构到主线。

## 已完成（当前基线）

- [x] **Step1/2 冻结**：canonical `data/` = BTC 720d + XAUT all；research roots 删除；Step3 reads 已清理。
- [x] **BTC v1** `ema_adx_band_btc_v1`（tag `step4-btc-v1`）；**XAUT v1** `ema_macro_trend_xaut_v1`（tag `step4-xaut-v1`）。
- [x] **Step4 无状态多策略**：`portfolio_decision` candidates/selected/suppressed；`portfolio_outcome_audit`（selected basis / counterfactual / timeout macro bars）。
- [x] **Execution core v1**：`OrderIntent` / `DecisionSource` / `Broker` / `FixedSlTpPolicy` / `PaperBroker` / `ExecutionLedger` / `Reconciler` / `ExecutionRunner`；`execution_outcome_audit`（basis=executed_order）；open/pending 语义对齐旧 order management；无 daily-loss halt。**2026-12-20：market+limit**（策略按 intent 选 type；release `order_types`/`default_order_type`；limit pending/timeout/cancel/partial/restart；research audit limit parity；dashboard pending limit）。
- [x] **Paper replay / actual dashboard**：`POST /api/paper/replay`（historical replay，非真钱）；Audits research/actual、Performance research/actual；旧 paper actual 归档，canonical actual/ledger 归零。
- [x] **Live A P0**：`BinanceMarginBroker` + `LiveLoop` + real `/live`；**无 env gate**：默认 `UNARMED` → `Arm live trading` → per-symbol `Start Live`；`Disarm` 停 loop（不自动平仓）；cap optional / risk 0.5%；fake tests + 真实 canary 未跑。
- [x] **Multi-symbol live**：每 symbol 独立 LiveLoop/Start/Stop；过程 flock；account 汇总；run_id 日志传播；无全局 total risk budget。
- [x] **Dashboard 语义命名**：`/overview` `/live` `/decisions` `/audits` `/performance` `/data` `/logs` `/tools`；API `/api/{meta,bindings,overview,decisions,audits,performance,data,live,executions,paper/replay}`；不再有 `/api/step4`、`*_v2` 模板/JS/CSS、`step4.py`、`v2.js`。
- [x] **Logging v1**：`run_log` flow/run/request 过滤 + scope/ids；`data/logs/app.jsonl`；`scripts/log_query.py`；`/api/logs`；`docs/notes/logging-design.md`。
- [x] **Legacy cleanup phase A+B+C**：旧 Sniper/Guardian/LiveRunner/LLM/Step3/旧 dashboard/旧 profiles/旧 scripts/tests 已清；`app.js`→`shell.js`；旧 `/api/health|gate|sessions|stream|...` 已移除；旧 docs → `docs/archive/legacy-2026-12/`。详见 `docs/notes/legacy-cleanup-audit-2026-12-19.md`（历史记录）。
- [x] **Current tests**：228 tests（`python3 -m pytest tests/ -q`）；`scripts/config_validate.py` 0 errors。

## 明确不做 / 已撤回

- **Daily-loss halt**：不是旧 order management 语义；默认撤回/不做。只有用户另行要求时才作为独立可选 risk guard。
- **旧 Sniper/Guardian/LiveRunner/LLM/Step3/旧 dashboard**：已删除，不恢复；旧文档只读。
- **Trailing overlay / partial TP**：v1 不采用；partial TP 未来可选但先 defer。

## 2026-12-20 — Research harness

- [x] `scripts/research_audit.py`：observations/config → stateless/stateful decisions → one-position simulation → dev/val/full + explicit timeout → MD/JSON/CSV；`research.py` 单一口径（simulate_selected）；docs `research-harness.md`。
- [x] B0/VP1/VP2 regression; 228 tests。
- [ ] Stateful strategy live state model（VP scenario 2 若要 live，需要状态来源/持久化）；当前研究 harness 的 `--sequence-strategy` 仅 research。
- [ ] `--from/--to` 目前是 decisions 后过滤，state 可能从窗口前带入；严格 OOS 需在窗口内重建或重置 state。

## 2026-12-20 — main-branch VP reference

- [x] `docs/notes/main-branch-vp-reference.md`: old main Sniper LLM VP: macro 1h×336 (14d) VP, 84% VA, micro 15m×192 aux; LLM only direction/template; deterministic geometry/anchors/SL/TP/veto; reference-only, not adopted.
- [ ] Next VP experiment (if resumed): 0-LLM macro 14d VP boundary + anchor/target geometry + limit entry; test 84% VA vs current 68% and RANGE/flow filters; do not port LLM classifier or old thresholds.

## 2026-12-20 — Macro-VP 0-LLM research

- [x] `main_vp.py` + configs + report: profile-derived VP bar count, config VA 84/86%, band far/avg SL, POC/opp/RR TP, ADX range filter, 15m flip/retest, old-main anchor geometry; no 5m; no partial/trailing.
- [x] Result: all negative after fees; only flip/retest has +gross (+15.4R) but dev negative/fee kills; no candidate; B0/live unchanged.
- [ ] Optional: flip/retest focused follow-up (target next HVN/POC; regime/template filter; dev OOS) only if we decide it is worth it.
- [ ] If later reintroduce PNG/LLM visual read: derive from same Observation/profile VP config (no separate PNG period); current Step4 has no active PNG.

- 追加：tight stop ~1 ATR → feeR 0.28–0.48；widen stop 2.25–2.5 ATR 明显改善但仍净负；不是复杂度问题，是 gross edge < cost；若继续，先解决 entry edge/selection，不要先加 partial/trailing。

- [x] Conditional selector test (`mode:context`): 1h POC/HVN/LVN/swing band + 15m rejection + RANGE/trend pullback + 2 ATR buffer; gross improves vs fixed fade but POC net −12.3, next HVN −20.5; no quality candidate. Acceptance/breakout branch still separate (flip test).

- 2026-12-20 cost correction: `taker_fee_rate: 0.00075` (BNB 25% discount; actual 0.075%/side); keep simple `2×fee×entry` R normalization. B0 rerun +14.668R; key VP numbers recalibrated; conclusions unchanged. No dual-notional complexity.

## 2026-12-20 — VP Role-Flip Short v1

- [x] 条件选择器实验：context rejection / EMA trend / joint range+trend / trend role-flip + CVD/volume filters.
- [x] **research candidate**: VP Role-Flip Short v1 (BTC short-only, 1h bear regime + macro VP VAL role flip + 15m retest; full n42 +14.18R, dev +10.21 / val +3.98; PF1.64; DD−10.02; 0.075% fee).
- [ ] Paper replay / forward watch; XAUT separate; long side unresolved; no live binding yet.

- v1 robustness: bootstrap mean CI −0.09..+0.77 (p≈0.065); Q3 −7.80R; 7/12 months positive; 0.1% fee net +12.09R; limit/microEMA/VA86 worse. Marginal; paper/forward required; no live.

## 2026-12-20 — VP Role-Flip Short 4R (current best)

- [x] TP 4R on v1 setup: full n39 +27.54R (avg +0.706, PF 2.12, DD −10.16); dev +22.28 / val +5.26; bootstrap CI +0.01..+1.42; monthly 7/12; Q3 −7.80R. 4R robust flags/EMA; 5R worse.
- [ ] Paper replay / forward; XAUT separate; long side unresolved; short-only/regime-specific; no live binding.

- XAUT 4R probes: short-only −5.51R; long −8.11R; both −13.61R → XAUT role-flip fails. BTC short-only research candidate saved; no live binding/release yet.

## 2026-12-20 — XAUT VP research

- [x] pure XAUT VP modes (role flip/edge fade/context/anchor/VAH reject/regime break) tested; all weak/negative.
- [x] XAUT candidate: **VP-conditioned EMA POC Short** — EMA baseline 2ATR/3R + 1h macro VP POC-above + CVD non-bull; final tol .25 full n23 +16.23R (PF2.29, DD−4.63), dev +10.06 / val +6.18; strict n21 +15.73; n23/val3 small; hybrid; not live-bound. Paper/forward needed.

- XAUT current best: **VP-Conditioned EMA POC Union Short** — baseline 2ATR/3R + (price≥POC−0.25ATR OR CVD bull) + volume<1.0; full n35 +20.17R (PF1.90, DD−7.63), dev+9.48/val+10.68; n small, hybrid, selection risk; not live.

- [x] VA84 canonical rebuild done (2026-12-20): config/distill/vp all 0.84; canonical BTC 34,645 / XAUT 24,414; 720d BTC 69,398; old VA68 archived; results unchanged; no live change. micro.vp kept at VA84; one-VP cleanup separate.

## 2026-12-21 — Strategy reset

- [x] restarted BTC 720d research; all 720d diagnosis; old 3 candidates history only.
- [x] **Step5 trend asset: BTC Trend Pullback Limit** — both sides, low win/large R; n49 +33.88R, PF1.85, DD−14.34R; early +16.76 / current +17.12; 7/8 quarters positive; research only.
- [x] mean-reversion negative: ~4,000 configs across RSI/BB/VP rejection/PD+sweep/VWAP/CVD/wick/range/low-vol/macro oversold; no quality asset; documented `reports/mean-reversion-negative.md`. No forced strategy.
- [ ] forward/paper validation; no live binding.

- [x] ~~Step5 mean-reversion asset: BTC CVD Divergence Short~~ — **ARCHIVED 2026-12-21** by user; lower quality than Trend; short-only; files in `research/step5/archive/cvd-divergence-short/`; not active.
- [ ] high-win/small-R mean-reversion still not found; no live.
- [ ] **Active candidate: BTC Trend Pullback Limit only** — next: productionization + paper replay (no live binding change).

- [x] **BTC live binding set** to `trend_pullback_limit` / `btc_trend_pullback_limit_r1`; **research/audit horizon set to 72h** (`audit_timeout_macro_bars: 72`; research_audit defaults to config); live no position timeout (SL/TP only); production entry parity 69/69; commit `34be6b7fd`; no live loop/orders started; full paper replay pending. XAUT unchanged.
- [ ] continue 720d high-win/small-R mean-reversion research in parallel (new hypothesis only; not a blocker for Trend live); no further Trend tuning on 720d.

## 2026-12-21 — XAUT reset

- [x] all available XAUT (24,414 obs, 254d; raw 268d) diagnostics; ATR/fee insight (feeR huge in low ATR; ATR pct≥50 filter).
- [x] **XAUT Trend Pullback Short** — short-only; n49 +32.72R, PF1.95, DD−11.06; early+10.53/current+22.20; Q2/Q3/Q4 positive; research only; no live change.
- [x] long trend / long MR all negative; short overbought RSI weak; no high-win/small-R XAUT asset yet.
- [ ] continue XAUT long/MR new hypotheses; paper replay; no XAUT live binding change.

- [x] XAUT walk-forward (2 folds): fixed OOS n36 +28.25R PF2.01; WF-selected n35 +11.52R PF1.41; only 2 folds/254d. Long MR recheck no quality (best macro RSI<20 n27 +4.20R, current negative).

- [x] XAUT long strong-trend recheck / sweep/VWAP/CVD/wick families: no long/MR asset; short trend asset remains only XAUT asset.

- [x] **XAUT VAL Reclaim Long** (mean-reversion long): n45 +13.565R PF1.49 DD−6.78; early+4.22/current+9.35; long-only.
- [x] **XAUT VAH Rejection Short** (mean-reversion short high-win): n22 +5.164R win63.6% PF1.51 DD−4.21; short-only; all quarters positive.
- [x] XAUT now: trend short + MR long + MR short; research only; no XAUT live change.

- [x] **XAUT live binding set** to two strategies: `xaut_trend_pullback_short_r1` (priority 10) + `xaut_val_reclaim_long_r1` (priority 20); production parity 2957/2957 + 559/559; tests 228; no live start/orders; paper replay pending. VAH rejection remains satellite.

- [x] **Live rollout plan** `docs/notes/live-rollout-plan-2026-12-21.md`: 2 symbols / 3 strategies; config/tests/parity pass; **no live start/orders**; full paper replay pending; user to Arm/Start.

- [x] **Phase 1 v0 — deterministic `scripts/diagnose_strategy.py`**: research JSON + features + exchangeInfo; digest flags timeout share, TP/SL price-band exceedance, feature slices, quarters, worst trades; sample outputs `research/diagnostics/2026-12-21/`; no LLM, read-only.

- [x] **Phase 2 minimal gate**: `scripts/experiment_gate.py` + `research/experiments.jsonl` baseline 31,689; XAUT Trend B 3R/4R/6R all REJECT (n<30 / bootstrap p05<0); XAUT paused, VAL C; BTC only live candidate.

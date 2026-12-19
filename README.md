> **状态：平台已冻结（2026-12-18）。** 见 [`docs/notes/platform-freeze.md`](docs/notes/platform-freeze.md)。单策略架构/A′ overrides/LLM raw trace/P3c 收尾已完成；旧多策略代码冻结只读；`DECISION_VERSION` 不变；默认 profile 仍 legacy `15m_1h`、主根 `backtest/` 未动；实盘/自动任务未启用。

# BinaryStar

Deterministic crypto trading engine. The LLM is a **market reader**, not a
calculator: it classifies the regime and stance; every price, order and exit is
computed in Python. (Evolution optionally asks the LLM for parameter-grid
hypotheses — "diagnose train evidence + propose a grid" — but acceptance is always
a deterministic train/test backtest; the LLM never picks trades or writes config.)

> **当前状态（2026-12-17）**：**方向交易暂停、LLM 支出暂停**。证据见 [长期记忆/决策台账](docs/notes/long-term-memory.md)：
> 方向（LLM/rule/动量/反转/简单 VP）无稳健预测力；`1h_4h` 高周期仍无成本后正期望；`vp_range` 有 OHLC 确认 bug 且几乎不交易；
> **LLM-as-strategy v1**（LLM 直接输出 action/订单 + 确定性 validator）pilot 净 −24.98R、no_fill 70%、方向低于 base（[报告](docs/notes/exp-llm-strategy-pilot.md)），**不采用、不改架构**。
> 系统保留为数据 + 特征 + 审计 + 评估 + 研究平台；无实盘、无运行中的 server/loop。重启条件与可选方向见长期记忆 §5。

## Flow

```mermaid
flowchart LR
    H["① history (raw)"] --> F["② feature (bounded window)"]
    F --> R["③ read (LLM)"]
    F --> S["snapshots (rendered on demand)"]
    S --> R
    R --> D["④ decision (strategies + arbitration)"]
    D --> A["⑥ audit (simulate; resolved only)"]
    A --> P["⑦ patch / evolution (grid or LLM-proposed grid → local validate → accept/reject; apply after report)"]
    D --> X["⑤ live / execution<br/>ExitPolicy"]
    X --> B["Binance"]
```

Each stage is **input-addressed**: its key = hash(inputs + version) → reruns are
idempotent, shared reads never pay the LLM twice, and live / backtest use the
same `run_one(symbol, ts)`. Layout & key formulas: [`docs/data-sop.md`](docs/data-sop.md)
and [`mock/README.md`](mock/README.md).

## Install

```bash
pip install -e .
cp .env.example .env          # BINANCE_API_KEY, BINANCE_API_SECRET, DEEPSEEK_API_KEY
```

Commands (data, decisions, audit/patch, live loop, dashboard) are in
[`docs/operations.md`](docs/operations.md); the backtest / self-evolution workflow is in
[`docs/backtest-sop.md`](docs/backtest-sop.md) (design: [`docs/evolution-design.md`](docs/evolution-design.md)).

## Layout

- `config/` — system / distill / execution / visual + prompts + strategies + symbols
- `src/store/` — content-addressed store: keys/versions, history (raw), artifacts, manifest, query
- `src/stages/` — stage functions + CLIs: `history` / `feature` / `read` / `decision` / `audit` / `patch` / `run` (+ `simulate`)
- `src/pipeline/` — data models, distill, chart, LLM read, arbitration
- `src/strategies/` — `vp_trend`, `vp_range`
- `src/execution/` — exit policy, executor, loop, gate, live runner
- `src/dashboard/` — FastAPI dashboard (Live / Decisions / Performance / Run / Logs / Tools)
- `mock/` — local sample data root (gitignored; `python3 scripts/build_mock.py`); covers hold/tp/sl/no_fill/open/pending
- `data/` — local data root (gitignored; layout as in `mock/`)

## Docs

- [`docs/operations.md`](docs/operations.md) — commands / runbook + config quick reference
- [`docs/backtest-sop.md`](docs/backtest-sop.md) — backtest root workflow (first run, weekly top-up, evolution loop, cross-root import)
- [`docs/evolution-design.md`](docs/evolution-design.md) — evolution v1 design (grid search + LLM proposal, train-only evidence, selection/version rules, report-first write-back)
- [`docs/validation-plan.md`](docs/validation-plan.md) — **验证/校准计划（待开工）**: cost/audit calibration, walk-forward & loss attribution (读错方向 vs 止损被扫), feature/rule baseline, read stability, dry-run → tiny live gates
- [`docs/evolution-v2-proposal.md`](docs/evolution-v2-proposal.md) — **进化 v2 提案（待拍板）**: 基于 P0-1/2/3 + P1-0 预研：成本/单仓位/多折口径、门禁、exit/风险宽度搜索、read 取舍、kill gate
- [`docs/notes/long-term-memory.md`](docs/notes/long-term-memory.md) — **长期记忆/决策台账（先读）**: 当前暂停状态、完整证据链、已建资产、重启条件与可选方向、资产位置/重建命令
- [`docs/notes/post-finalize-todo.md`](docs/notes/post-finalize-todo.md) — **Post-finalize checklist**: 旧数据删除→新根 `data/` 重拉最新 raw→归档脚本→重跑全 flow；命名已迁 `TIMEFRAME_PROFILE`/`DATA_ROOT`、`--timeframe`/`--data-root`
- [`docs/notes/design-step2-observation.md`](docs/notes/design-step2-observation.md) — **Step 2 Observation v1**: 分组观测 JSON（timeframes.micro/macro + levels/positioning/regime/quality）；指标/VP/S-R带/背离/持仓/事件；独立 observation artifact（不改旧 key）；393 tests
- [`docs/notes/step2-calibration.md`](docs/notes/step2-calibration.md) — Step2 一次性数值校准/启发式抽样（非 workflow；参考公式对照/no-lookahead/24 ts 统计）
- [`samples/README.md`](samples/README.md) — 当前只剩新根测试 fixture（BTC Observation JSON）；旧 sample PNG/旧 read 已删；Step3 每次 runtime 只生成 2 张 structure PNG（macro 1h + micro 15m），不落盘
- [`docs/notes/data-inventory.md`](docs/notes/data-inventory.md) — **Step1→Step2 数据清单**: Step1 raw 文件/行数/字节/字段；Step2 分组/叶子/字节/投影（BTC 33.7KB/obs、~1539 指标叶子；XAUT 36.1KB/obs）
- [`docs/notes/step1-step2-final-review.md`](docs/notes/step1-step2-final-review.md) — **Step1/Step2 final review + freeze**（symbol/period/契约/修复/验证/冻结规则）；[`docs/notes/future-cleanup.md`](docs/notes/future-cleanup.md) — 未来清理清单
- [`docs/notes/design-step3-observation-read.md`](docs/notes/design-step3-observation-read.md) — **Step3 observation_read**（LLM strategy-agnostic 非权威 Read；schema/key/prompt/live 样例）；[`docs/notes/design-step4-interface-contract.md`](docs/notes/design-step4-interface-contract.md) — Step4 接口契约（未实现）；[`docs/notes/step3-read-offline-eval.md`](docs/notes/step3-read-offline-eval.md) — Step3 离线 eval 小样本；[`docs/notes/design-step4-strategy-decision.md`](docs/notes/design-step4-strategy-decision.md) — **Step4 strategy_decision 设计 v0.2（已实现核心 + 0-LLM baseline）**；[`research/step4/reports/step4-baseline-eval.md`](research/step4/reports/step4-baseline-eval.md) — baseline 结果；[`research/step4/reports/step4-read-ab.md`](research/step4/reports/step4-read-ab.md) — 小样本 read A/B（无改善；不把 required 加进当前策略）；[`docs/notes/step1-3-final-report.md`](docs/notes/step1-3-final-report.md) — **Step1–3 新根 180d + Step3 standalone 两轮结果（v1.2 方向未通过；Step4 暂停）**；[`docs/notes/cleanup-log-2026-12-19.md`](docs/notes/cleanup-log-2026-12-19.md) — phase1 已删旧 backtest/；新 data/ 唯一；legacy code 待 phase2；[`research/step4/reports/step4-audit-tooling.md`](research/step4/reports/step4-audit-tooling.md) — **Step4 研究 audit 工具（数据覆盖/逐笔/funnel/完整性/分组）**；[`research/step4/reports/step4-research-log.md`](research/step4/reports/step4-research-log.md) — 策略研究 log；[`research/step4/reports/step4-strategy-research-report.md`](research/step4/reports/step4-strategy-research-report.md) — **Step4 策略研究阶段报告（720d 最终候选 `ema_adx28_30_atr2p5`：BTC +19.629R / 30 closed / PF 2.53；old/new 均正；BTC-only；XAUT 不稳健）**
- [`docs/notes/snapshot-generator.md`](docs/notes/snapshot-generator.md) — **Snapshot Generator**: Step2/Step1 → 文本快照；PNG 仅 runtime 临时生成，不落盘；`scripts/snapshot.py`
- [`docs/notes/data-v1.md`](docs/notes/data-v1.md) — **Step 1 Market Raw Data v1（冻结契约）**: 来源/字段/API 限制、存储、QA+sha256 manifest、profile/数据根/symbol 切换 runbook；自评 9/10
- [`docs/notes/exp-single-strategy-baseline.md`](docs/notes/exp-single-strategy-baseline.md) — **单策略 shadow baseline（0 LLM，1/4 样本 329 ts）**: vp_trend 49 单/28 closed −3.19R（gross +7.39/fee +10.58）、vp_range 1 单 −1.26R；单策略本身不产生 edge；费用仍是漏损
- [`docs/notes/exp-v2-read-ab.md`](docs/notes/exp-v2-read-ab.md) — **v2 read 小型配对 A/B（N=20）**: 成功/0 fallback/trace 完整，但方向准确率仍远低于 base；v2 富输入未带来方向提升；token 成本高 → 不支持为方向扩 LLM 投入
- [`docs/notes/design-strategy-prompt-v2-read.md`](docs/notes/design-strategy-prompt-v2-read.md) — **策略 prompt/kind + v2 observation 接 read**: 策略 bundle prompt/kind；v2 digest 仅 v2 profile 进 read 上下文；1 次真实 v2 read smoke trace 验证（input ~9.6k tokens；建议先裁剪 v2 prompt 再做 A/B）
- [`docs/notes/design-llm-raw-observability.md`](docs/notes/design-llm-raw-observability.md) — **LLM raw 可观测性修复**: raw/reasoning/usage/finish_reason/prompt/attempts 落 read artifact；失败重试且不缓存 fallback；不改 read_key；旧 reads 兼容
- [`docs/notes/design-single-strategy-overrides.md`](docs/notes/design-single-strategy-overrides.md) — **单策略 Run + Strategy Overrides（A′；P0/P1a/P1b/P1c + 单策略架构 P0–P3c 活跃路径完成（A′ overrides、单策略 CLI/API/UI/loop、旧 patcher 删除、arbitrate/others 冻结只读）；DECISION_VERSION 不变；旧多策略代码仅兼容）**: `config/instruments.yaml` 注册表 + `strategies/<name>/overrides/<SYM>.yaml` 域命名空间；strategy-aware exit/execution/keys；P1/P2 待做 — **单策略 Run + Strategy Overrides 设计与全局影响**: 建议单一 `config/instruments.yaml` 注册表 + `overrides.<domain>` 命名空间（复审后改 A′；加/删 symbol 一条记录）、strategy-aware exit/execution/key、单策略 workflow 与 P0–P3 迁移
- [`docs/notes/config-architecture-review.md`](docs/notes/config-architecture-review.md) — **Config/Prompt/架构评审**: 未用/误导配置、prompt 归属（不平铺/策略目录）、命名与路径小修、TF profile/策略插件/symbol/进化四大 topic 评估与 P0–P3 计划
- [`docs/notes/exp-feature-v2.md`](docs/notes/exp-feature-v2.md) — **Feature v2 落地**: 新 profile `15m_1h_v2`/`1h_4h_v2`；把 P0/P1 蒸馏（flow/derived series/VP zones+nearest S/R）写进 `features.v2`；legacy 不动；4 个 v2 shadow 已构建
- [`docs/notes/exp-cost-aware-order-probe.md`](docs/notes/exp-cost-aware-order-probe.md) — **成本感知候选几何**: fee_R/min risk%/netRR 硬门槛后净亏收敛但仍无稳健 edge；zone 不优于 ATR 基线；XAUT 需宽止损且仍负
- [`docs/notes/exp-zone-order-probe.md`](docs/notes/exp-zone-order-probe.md) — **zone 候选几何 0-LLM 回测**: zone 锚点可执行但默认窄止损 fee_R 失控；min_risk 1.5 ATR 后仍全负且不优于 ATR 基线；XAUT 成本结构性不可行
- [`docs/notes/exp-distill-v2-deep.md`](docs/notes/exp-distill-v2-deep.md) — **蒸馏 v2 深化诊断**: VP 区 vs 置换安慰剂（S/R 位置无稳定优势；prior support 线索不一致）；rv24/LS/OI 对波动/风险有价值、方向弱；字段取舍 P0/P1/P2
- [`docs/notes/design-distill-v2.md`](docs/notes/design-distill-v2.md) — **蒸馏 v2（侧车收集层）**: VP 支撑/阻力区（多窗口/前窗/触碰/守住-突破）、derived 序列（OI/LS/funding）、flow/micro；不改 legacy；诊断见 [exp-distill-v2.md](docs/notes/exp-distill-v2.md)
- [`docs/notes/exp-sniper-borrow-stages1-3.md`](docs/notes/exp-sniper-borrow-stages1-3.md) — **阶段 1–3 实验（借鉴 main；已完成，No-go）**: 因子/gate 诊断（0 LLM）→ 确定性模板/几何引擎（0 LLM）→ gate WAKE 小预算 LLM classifier（209 次）；全负/无 edge，不整合、不再投 LLM
- [`docs/notes/analysis-main-branch-twin-star.md`](docs/notes/analysis-main-branch-twin-star.md) — **主分支（main/双子星）Session/LLM 分析 + 借鉴计划**: 旧版 LLM 直出单子 vs 现版 classifier+确定性几何/veto/置信度；因子/Sniper gate；Evolver 白名单；分阶段整合计划（保 profile/蒸馏/进化）
- [`docs/evolution-system.md`](docs/evolution-system.md) — **可持续进化与可信度框架 v2**: 分层覆盖矩阵、v2 口径/门禁、每轮流程、无遗漏检查日历、分层实验协议、路线图与当前状态
- [`docs/notes/design-timeframe-profiles.md`](docs/notes/design-timeframe-profiles.md) — **周期无关架构设计（调查+方案）**: Timeframe Profiles、自动算/配置/不变分类、key/审计/数据根缺口与迁移路线
- [`docs/validation-plan.md`](docs/validation-plan.md) · [`docs/notes/`](docs/notes/) — 验证/校准清单与 P0/P1 报告；数据扩展（含 Binance Vision 归档回填可行性）见 `docs/notes/plan-data-*.md`
- [`docs/strategy-lab-design.md`](docs/strategy-lab-design.md) — **future/backlog**: LLM-written strategies (multi-round proposals → parameterized templates/DSL → sandboxed code), validation discipline, review flow
- [`docs/data-sop.md`](docs/data-sop.md) — storage data SOP (layers, keys, cost, backup, recovery)
- [`docs/architecture.md`](docs/architecture.md) — architecture + work log + backlog

- [`docs/notes/step4-btc-v1.md`](docs/notes/step4-btc-v1.md) — **Step4-BTC v1 FINAL（tag `step4-btc-v1`）：`ema_adx_band` / `ema_adx_band_btc_v1`；主线 symbol binding、read_mode=none、fixed SL/TP、exit_overlay none；研究归档 `research/step4/`**

- **data canonical 收口（2026-12-19）**：`data/` = BTC 720d（34,654 obs）+ XAUT 全部可用（12,161 obs，2026-03-26 上市后）；旧 180d + Step3 119 reads 归档 `research/step4/data_180/`；`data_360/`、`data_720/` 保留 research roots。

- [`research/step4/reports/step4-trailing-report.md`](research/step4/reports/step4-trailing-report.md) — **BTC trailing overlay 调研：无 old/new 都改善的配置；不采用 trailing，v1 fixed SL/TP 保持**

- [`docs/notes/step4-xaut-v1.md`](docs/notes/step4-xaut-v1.md) — **Step4-XAUT candidate v1 (`ema_macro_trend_xaut_v1`)：macro 1h cross short-only + risk filters；55 closed net +13.917R / PF 1.41；dev +9.80 / val +4.12；short-only/down-regime 风险**

- [`research/step4/reports/step4-portfolio-phase1.md`](research/step4/reports/step4-portfolio-phase1.md) — **multi-strategy portfolio phase1：symbol `strategies` + 显式 priority + one-symbol-one-order arbitration simulator；426 tests；live/stage/dashboard 接入待 phase2**

- [`research/step4/reports/step4-portfolio-phase2.md`](research/step4/reports/step4-portfolio-phase2.md) — **multi-strategy portfolio phase2：Step4 无状态 `portfolio_decision`（candidates + selected + suppressed_by_priority；无 busy/owner）；429 tests**

- [`research/step4/reports/step4-portfolio-outcome-audit.md`](research/step4/reports/step4-portfolio-outcome-audit.md) — **Step4 post-trade outcome audit：`portfolio_outcome_audit` stage（selected decision → future raw → tp/sl resolved；counterfactual 标记；435 tests）**

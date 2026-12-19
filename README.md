# BinaryStar — Step1–4 research workflow

> **Status: Step1–4 research / decision-data plane 已冻结（2026-12-19）**；live trading、order management 消费 Step4、dashboard、evolution **尚未接入**。
> 当前 review & 清理记录：[`docs/notes/step1-4-review-2026-12-19.md`](docs/notes/step1-4-review-2026-12-19.md)；下一步 TODO：[`TODO.md`](TODO.md)。

## 当前是什么

- **Step1 raw / Step2 Observation**：冻结；canonical 数据根 `data/` = **BTC 720d（34,654 obs）+ XAUT 全部可用（12,161 obs；2026-03-26 上市后）**；旧 `data_360/`、`data_720/`、`data_xaut_1h4h/`、`data_180/` 已删除（历史报告保留）。
- **Step3 observation_read**：代码/config/prompt 保留，**可选、默认 `read_mode: none`，当前不调用**；canonical 根没有 reads；历史上 180d 的 119 条 reads 在 `research/step4/archive/step3_reads_180d/`。
- **Step4 strategy_decision / portfolio_decision**：本地 0-LLM 决策；支持 symbol binding、多策略 priority、无状态 candidates + selected。
- **Step4 portfolio_outcome_audit**：post-trade outcome audit（selected decision → future raw → **tp/sl/timeout** resolved；`t1`=next micro open；timeout=macro-relative `audit.timeout_macro_bars`；counterfactual 标记）。
- **New dashboard (v2) 已上线只读页面**：`/overview` `/live`(placeholder) `/decisions` `/audits` `/performance` `/data` `/logs` `/tools`；Step4-only API `/api/step4/*`。旧 `/run`/Evolution/旧 decision/read/hash 页面从新 nav 移除（旧 API/JS/tests 保留 legacy）。
- **未接**：order management / live loop 消费 Step4 selected；dashboard 的 live 实际交易（placeholder）；evolution；实际成交 audit；forward/live 验证。

## 当前两个策略（research-final）

| symbol | release | 方向 | 数据 / split | full net R | PF | worst | maxDD | 备注 |
|---|---|---|---|---:|---:|---:|---:|---|
| BTCUSDT | `ema_adx_band_btc_v1` | both | 720d / dev+val | **+19.629**（n30） | 2.53 | −1.34 | −2.49 | old +13.248 / new +6.381；tag `step4-btc-v1` |
| XAUTUSDT | `ema_macro_trend_xaut_v1` | **short-only** | 9mo / dev+val | **+13.917**（n55） | 1.41 | −1.94 | −6.86 | dev +9.801 / val +4.116；仅 2026-04→12 下行期；tag `step4-xaut-v1` |

> 两者都是 **research candidate v1**，不是 live/forward validated；XAUT short-only/down-regime 风险最大；详见 [`step4-btc-v1.md`](docs/notes/step4-btc-v1.md)、[`step4-xaut-v1.md`](docs/notes/step4-xaut-v1.md)。
> Trailing overlay 已研究，**不采用**；v1 保持 fixed SL 2.5 ATR (BTC) / 2.0 ATR (XAUT) + TP 2R。

## 当前 Flow（Step1–4）

```mermaid
flowchart LR
  H[Step1 history/raw] --> O[Step2 Observation]
  O -. optional .-> R[Step3 observation_read]
  O --> SD[Step4 strategy_decision<br/>single]
  O --> PD[Step4 portfolio_decision<br/>multi: candidates+selected]
  R -. read_mode=required .-> SD
  R -. read_mode=required .-> PD
  SD --> OA[Step4 portfolio_outcome_audit]
  PD --> OA
  OA -. next .-> DASH[dashboard]
  OA -. next .-> EVO[evolution]
  PD -. next .-> OM[order management / live]
  OM -. next .-> DASH
```

- **single** binding → `strategy_decision` artifact（保持原路径）。
- **multi** binding（`strategies: [...]`）→ `portfolio_decision`（无状态）：`candidates` 按 priority、`selected` 最高优先级合法 enter、`suppressed_by_priority`；**不处理 busy/owner**（那属 order management/live loop）。
- `portfolio_outcome_audit` 审计 **selected decision** 的 forward outcome（`basis=selected_decision`, `counterfactual=true`, `execution_ref=null`）；**不是 actual execution**；resolved = tp/sl/**timeout**；`t1`=next micro open，timeout 用 macro bars（15m_1h 48 / 1h_4h 24，profile `audit.timeout_macro_bars`）。
- 旧 Stage 6 `src/stages/audit.py`（旧 `decision` + legacy exit_policy）仍在，但**不是 Step4 audit**；旧 dashboard/live 仍走 legacy 链路。

## 配置（主入口）

- 主 binding：[`config/strategy_decision.yaml`](config/strategy_decision.yaml) — `symbols.<SYM>.strategies: [{strategy, release, priority, read_mode, exit_overlay}]` + `portfolio: {max_positions: 1, selection: priority}`；当前 BTC/XAUT 各 1 个 release（priority 10）。
- releases：`config/strategies/ema_adx_band_btc_v1.yaml`、`config/strategies/ema_macro_trend_xaut_v1.yaml`。
- defaults：`exit_overlay: {mode: none}`（BTC/XAUT 不 override）；`read_mode: none`；risk_pct 0.5 / min_rr_net 1.2 等。
- **Overrides 现状**：Step4 用 **release params + symbol binding + research YAML overrides**；旧的 A′ `strategies/<name>/overrides/<SYM>.yaml` 仅 legacy dashboard/live 用，不再用于 Step4 主线。
- 多策略 priority 固定写配置；dashboard 未来只做选 symbol/start-stop/只读；不 live 拖拽。

## 常用命令

```bash
# 校验 / 测试
python3 scripts/config_validate.py
python3 -m pytest tests/ -q

# Step4 single（例如 BTC；--no-write 只看）
python3 -m src.stages.strategy_decision BTC --ts 1796052600000 --no-write

# Step4 post-trade outcome audit（读已有 portfolio_decision / strategy_decision）
python3 -m src.stages.portfolio_outcome_audit BTCUSDT
python3 -m src.stages.portfolio_outcome_audit XAUTUSDT --source single

# multi-strategy research（需要 >=2 个 release 的 binding；当前仅单测合成验证）
python3 scripts/step4_portfolio_research.py --root data --symbol XAUTUSDT --config <multi.yaml> --out /tmp/portfolio.md

# Step4 research / data audit
python3 scripts/step4_data_audit.py --root data --symbols BTCUSDT,XAUTUSDT --out /tmp/audit.md
python3 scripts/step4_strategy_audit.py --root data --symbols BTCUSDT --base research/step4/base/strategy_decision.ema_adx_band_btc_v1.yaml --variants research/step4/configs/ema_trend_round7_adxcap.yaml --variant-id ema_adx28_30_atr2p5 --out /tmp/strategy-audit.md
```

> 历史研究命令里出现的 `data_360/`、`data_720/`、`data_xaut_1h4h/` 已删除；canonical `data/` 已合并对应数据；历史报告保留为证据，不要再引用已删根。

## 目录

- `config/` — 主 binding、releases、Step2/3 configs、legacy configs
- `src/` — 当前 Step1–4 + legacy（旧 dashboard/live 仍用旧 `src/strategies`、`src/execution`、旧 stages）
- `research/step4/` — 研究归档：`configs/`、`reports/`、`base/`、`archive/step3_reads_180d/`；索引 [`research/step4/README.md`](research/step4/README.md)
- `data/` — canonical，gitignored（3.0G）
- `docs/notes/` — 当前设计/冻结/研究文档；旧文档在 `docs/archive/legacy-2026-12/`
- `docs/order-management/` — moved to `docs/archive/legacy-2026-12/order-management/` (old MarginOrderExecutor checklists)
- `scripts/` — 当前 Step4 研究/审计脚本 + 大量 legacy 脚本（见 TODO）
- `tests/` — 456 tests

## Execution core v1（paper-first；2026-12-19）

- **open/pending 语义（对齐旧 MarginOrderExecutor）**：open 持仓 = owner，不新开/不反转，只 SL/TP/OCO；pending 未成交 → 新 ENTER cancel 旧 pending + 新 execution_ref 下单；HOLD 保留 pending；旧 pending `cancelled` 不进 actual audit。**没有 daily-loss halt（旧 order management 无此概念；默认撤回）。**


- 新 order management 核心（domain naming，不新增 `step4_*`）：`intents.py` / `decision_sources.py` / `brokers.py` / `exit_policies.py` / `paper_broker.py` / `ledger.py` / `reconciler.py` / `execution_runner.py`。
- 复用现有 `BinanceMarginClient`/`Executor` sizing/`ExecutionGate` 思路；旧 `live_runner.py`/`exit_policy.py`/`guardian_adapter.py` 仍 legacy（新 `FixedSlTpPolicy` 不启用旧 BE/trail/partial）。
- actual audit：`execution_outcome_audit`（`basis=executed_order`、`counterfactual=false`、`execution_ref`、actual fills/fees）；与 selected `portfolio_outcome_audit` 分开。
- 已实现 paper：next micro open fill、OHLC/SL-first/gap、fee、one symbol one order、busy 忽略新 decision、startup reconcile、ledger。
- 尚未：Binance live broker/threaded runner、dashboard Actual/Live 真页面、legacy 退役。
- 设计/复用：`docs/notes/order-management-architecture.md`（旧 reuse map 在 archive）。

## Logging（2026-12-19）

- 结构化日志：`data/logs/app.jsonl`；`run_id` / `flow_id` / `request_id` / `execution_ref` / `decision_ref` 贯穿 Step1–4 → execution → audit → dashboard。
- 设计/事件目录：`docs/notes/logging-design.md`；查询：`python3 scripts/log_query.py --flow req_... --json` / `--run_id` / `--execution-ref`；dashboard `/logs`（Flow/Run 列）。
- 已加：history 既有；observation item/skip；strategy_decision per-decision；outcome audit outcome/open/pending；execution reconcile/submitted/fill/protect/exit/skip；paper start/done；actual audit per actual；dashboard request/preflight/paper_replay/audit_run/client_error。
- **Live A（2026-12-19）**：`BinanceMarginBroker` + `LiveLoop` + per-symbol `/live`；**无 env**：启动默认 `UNARMED` → `Arm live trading` → per-symbol Start；cap optional/risk 0.5%/无 daily-loss halt；详见 `docs/notes/live-a-design.md`。真实 canary/forward validation 尚未开始。

## Actual paper execution（2026-12-19）

- 新 core 的 paper replay：`python3 -m src.stages.paper_replay XAUTUSDT`（Step4 selected → ExecutionRunner/PaperBroker → ledger → `execution_outcome_audit`；**historical replay，不是真钱**；0 LLM；real-money live OFF；默认 fresh 会重置该 symbol 的 paper ledger/actual audits）。
- Dashboard：Audits Basis 筛选（All/Research/Actual paper）、Performance Source selector（Research/Actual）、Overview Actual paper 区、`/live` Execution controls（mode paper/live-off、symbol、cap、risk override、paper equity、Preflight、Run fresh paper replay）+ per-symbol ledger/actual。
- 历史 paper replay（historical paper replay；**不是真钱**；cap 100 / risk base=cap / risk 0.5% → $0.50）：BTC size_zero（< min qty）跳过；XAUT 1 closed TP +1.954；XAUT 重叠 selected 被 owner 阻塞，paper actual 1 笔 vs research counterfactual 2 笔。**2026-12-19：该旧 paper actual 已归档到 `research/step4/archive/paper_actual_xaut_20261216/`，canonical actual/ledger 归零，避免与 live actual 混淆。**
- `execution_outcome_audit` artifact：`basis=executed_order`、`counterfactual=false`、`execution_ref`、actual fills/exit/fee。
- 自评：**9/10**（paper-first execution + actual dashboard）；10/10 还差真实 Binance live adapter/threaded loop、真实 multi-release、legacy 退役、forward。
- 说明/QA：`docs/notes/execution-actual-v1.md`、`docs/notes/evidence/dashboard-v2/actual-*`、`live-paper.png`。

## Dashboard v2（Step4-only）

- 新页面：`/overview`（bindings + latest selected/audit + KPIs）、`/live`（order mgmt 未接 placeholder）、`/decisions`（candidates/selected/suppressed + detail；默认 ENTER，可切换 all + 分页）、`/audits`（portfolio_outcome_audit；basis=counterfactual；Run audit）、`/performance`（outcome KPIs/equity/by release/side；symbol filter）、`/data`（canonical/Step3/bindings）、`/logs`（v2 event stream）、`/tools`（position size；从 Step4 selected 带入）。
- 新 API：`/api/step4/{bindings,overview,decisions,decision/{symbol}/{key},audits,audits/run,performance,data,live}`。
- 旧 `/run` → `/overview`；旧 Evolution UI 不在新 nav；旧 `/api/sessions|performance|patches|audits` 仍留供 legacy/tests；旧 dashboard JS/templates 保留未删（后续清理）。
- 启动：`python3 -m src.dashboard.server -p 8080`（默认数据根 canonical `data/`）；当前 QA 实例运行于 `http://127.0.0.1:8123`。
- QA：`docs/archive/legacy-2026-12/notes/dashboard-v2-qa-2026-12-19.md`（桌面/390px 移动端；Playwright；self-score 9/10；无 console error；no page overflow）。

## 当前文档（先读）

- [Step1–4 review & verdict](docs/notes/step1-4-review-2026-12-19.md)
- [TODO / 下一步](TODO.md)
- [Dashboard redesign plan + audit t1/timeout](docs/archive/legacy-2026-12/notes/dashboard-redesign-plan-2026-12-19.md)
- [Dashboard v2 QA / self-score](docs/archive/legacy-2026-12/notes/dashboard-v2-qa-2026-12-19.md)
- [9→10/10 roadmap](docs/notes/dashboard-10-roadmap.md)
- [Decision grid / micro × N](docs/notes/decision-grid.md)
- [15m grid pilot report](research/step4/reports/step4-grid15m-v1-pilot.md) — **pilot gate 不支持切 15m（one-position busy）**
- [Order management 复用地图](docs/archive/legacy-2026-12/notes/order-management-reuse-map.md)
- [Order management architecture & naming](docs/notes/order-management-architecture.md)
- [Logging design / event catalog](docs/notes/logging-design.md)
- [Performance metrics — R / cumulative / USDT](docs/notes/performance-metrics.md)
- [Step4-BTC v1](docs/notes/step4-btc-v1.md) · [Step4-XAUT v1](docs/notes/step4-xaut-v1.md)
- [Step4 research archive index](research/step4/README.md)
- [multi-strategy phase2](research/step4/reports/step4-portfolio-phase2.md) · [outcome audit](research/step4/reports/step4-portfolio-outcome-audit.md)
- [cleanup log](docs/archive/legacy-2026-12/notes/cleanup-log-2026-12-19.md)
- Step1/2 冻结（Step3 LLM 已退役）：`docs/notes/design-step2-observation.md`；旧 Step3/旧数据冻结文档在 `docs/archive/legacy-2026-12/notes/`
- 旧架构/实验/冻结前文档：`docs/archive/legacy-2026-12/`（仅历史参考）

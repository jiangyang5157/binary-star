# BinaryStar — 0-LLM live trading + Step1–4 research workflow

> **Status (2026-12-20)**：**canonical 切换为 15m unified**（`data_15m/` + `15m_1h_m15`，decision grid 15m）；旧 30m `data/` 已删除（raw 15m/1h history 移到 `data_15m/`，旧日志归档）。**0-LLM execution core、Binance Spot Margin live（per-symbol live）、dashboard** 已接入；live 与 research 使用同一个 15m grid/profile。
> 真实账户 canary / forward validation **尚未开始**；当前 **228 tests**（以 `pytest --collect-only` 为准）。下一步见 [`TODO.md`](TODO.md)；live 设计与限制见 [`docs/notes/live-a-design.md`](docs/notes/live-a-design.md)、[`docs/notes/multi-symbol-live.md`](docs/notes/multi-symbol-live.md)。

## 当前是什么

- **Step1 raw / Step2 Observation**：canonical 数据根 **`data_15m/`**（`15m_1h_m15`，15m decision grid）；现有 30d 15m pilot artifacts（2026-11-19→12-18），正在扩到 360d；raw 15m/1h history 已移入 `data_15m/<SYM>/history/`。旧 30m `data/` 已删除（见 `research/step4/archive/data-30m-removed-20261220.md`）。
- **Step3 observation_read**：**已退役**（代码/config/prompt 已删；`read_mode=required` 被 builder 拒绝，当前只支持 `read_mode: none`）。canonical 根没有 reads；历史 119 条 reads 已不在归档中。
- **Step4 strategy_decision / portfolio_decision**：本地 0-LLM 决策；支持 symbol binding、多策略 priority、无状态 candidates + selected。
- **Step4 portfolio_outcome_audit**：post-trade outcome audit（selected decision → future raw → **tp/sl/timeout** resolved；`t1`=next micro open；timeout=macro-relative `audit.timeout_macro_bars`；counterfactual 标记）。
- **Execution core v1**：`OrderIntent → ExecutionRunner + PaperBroker/BinanceMarginBroker + FixedSlTpPolicy + ExecutionLedger + Reconciler`；actual audit 基于 executed order/fill。
- **Live A + multi-symbol live**：`BinanceMarginBroker` + `LiveLoop`；`/live` 为真实 live 页面（Arm/Disarm + per-symbol Start/Stop）；**无 env gate**。
- **Dashboard**：`/overview` `/live` `/decisions` `/audits` `/performance` `/data` `/logs` `/tools`；dashboard API 使用语义路径（见下，不再有 `/api/step4` 或 `*_v2` 文件）。

## 当前两个策略（30m research-final / 旧 baseline）

| symbol | release | 方向 | 数据 / split (30m historical) | full net R | PF | worst | maxDD | 备注 |
|---|---|---|---|---:|---:|---:|---:|---|
| BTCUSDT | `ema_adx_band_btc_v1` | both | 720d / dev+val | **+19.629**（n30） | 2.53 | −1.34 | −2.49 | old +13.248 / new +6.381；tag `step4-btc-v1` |
| XAUTUSDT | `ema_macro_trend_xaut_v1` | **short-only** | 9mo / dev+val | **+13.917**（n55） | 1.41 | −1.94 | −6.86 | dev +9.801 / val +4.116；仅 2026-04→12 下行期；tag `step4-xaut-v1` |

> 两者都是 **research candidate v1**，不是 live/forward validated；XAUT short-only/down-regime 风险最大；详见 [`step4-btc-v1.md`](docs/notes/step4-btc-v1.md)、[`step4-xaut-v1.md`](docs/notes/step4-xaut-v1.md)。
> Trailing overlay 已研究，**不采用**；v1 保持 fixed SL 2.5 ATR (BTC) / 2.0 ATR (XAUT) + TP 2R。

## 当前 Flow（0-LLM）

```mermaid
flowchart LR
  H[Step1 history/raw] --> O[Step2 Observation]
  O --> SD[Step4 strategy_decision<br/>single]
  O --> PD[Step4 portfolio_decision<br/>multi: candidates+selected]
  SD --> OA[Step4 portfolio_outcome_audit]
  PD --> OA
  PD --> OM[ExecutionRunner<br/>paper or Binance live]
  OM --> EA[execution_outcome_audit]
  OA --> DASH[dashboard]
  EA --> DASH
  OM --> DASH
```

- **single** binding → `strategy_decision` artifact（保持原路径）。
- **multi** binding（`strategies: [...]`）→ `portfolio_decision`（无状态）：`candidates` 按 priority、`selected` 最高优先级合法 enter、`suppressed_by_priority`；**不处理 busy/owner**（那属 execution / live loop）。
- `portfolio_outcome_audit` 审计 **selected decision** 的 forward outcome（`basis=selected_decision`, `counterfactual=true`, `execution_ref=null`）；**不是 actual execution**；resolved = tp/sl/**timeout**；`t1`=next micro open，timeout 用 macro bars（15m_1h 48 / 1h_4h 24，profile `audit.timeout_macro_bars`）。
- 旧 Stage 6 audit / 旧 dashboard / 旧 live 链路已删除；不存在 legacy `stages/audit.py`、`src/strategies`。

## 配置（主入口）

- 主 binding：[`config/strategy_decision.yaml`](config/strategy_decision.yaml) — `symbols.<SYM>.strategies: [{strategy, release, priority, read_mode, exit_overlay}]` + `portfolio: {max_positions: 1, selection: priority}`；当前 BTC/XAUT 各 1 个 release（priority 10）。
- releases：`config/strategies/ema_adx_band_btc_v1.yaml`、`config/strategies/ema_macro_trend_xaut_v1.yaml`。
- defaults：`exit_overlay: {mode: none}`（BTC/XAUT 不 override）；`read_mode: none`；risk_pct 0.5 / min_rr_net 1.2 等。
- **Overrides 现状**：Step4 用 **release params + symbol binding + research YAML overrides**；旧 A′ `strategies/<name>/overrides/<SYM>.yaml` 已清理。
- 多策略 priority 固定写配置；dashboard 只做选 symbol/start-stop/只读；不 live 拖拽。

## 常用命令

```bash
# 校验 / 测试
python3 scripts/research_audit.py --symbol BTCUSDT --config research/step4/base/strategy_decision.macro_pullback_btc_v1.yaml --timeout-hours 48 --split all --out /tmp/research-b0.md --json-out /tmp/research-b0.json
python3 scripts/obs_snapshot_png.py --symbol BTC --layout separate   # workflow-consistent macro 1h×336 + micro 15m×240; VP VA 84%
python3 scripts/obs_snapshot_png.py --symbol BTC --layout separate --va-ratio 0.84
python3 scripts/obs_snapshot_png.py --symbol BTC --out research/step4/reports/snapshots/obs_snapshot_btc_20261219.png
python3 scripts/config_validate.py
python3 -m pytest tests/ -q

# Step4 single（例如 BTC；--no-write 只看）
python3 -m src.stages.strategy_decision BTC --ts 1796052600000 --no-write

# Step4 post-trade outcome audit（读已有 portfolio_decision / strategy_decision）
python3 -m src.stages.portfolio_outcome_audit BTCUSDT
python3 -m src.stages.portfolio_outcome_audit XAUTUSDT --source single

# multi-strategy research（需要 >=2 个 release 的 binding；当前仅单测合成验证）
python3 scripts/step4_portfolio_research.py --root data_15m --symbol XAUTUSDT --config <multi.yaml> --out /tmp/portfolio.md

# Step4 research / data audit
python3 scripts/step4_data_audit.py --root data_15m --symbols BTCUSDT,XAUTUSDT --out /tmp/audit.md
python3 scripts/step4_strategy_audit.py --root data_15m --symbols BTCUSDT --base research/step4/base/strategy_decision.ema_adx_band_btc_v1.yaml --variants research/step4/configs/ema_trend_round7_adxcap.yaml --variant-id ema_adx28_30_atr2p5 --out /tmp/strategy-audit.md
```

> 历史 30m 研究命令里的 `data/`/`data_360/`/`data_720/`/`data_xaut_1h4h/` 已删除（旧 30m 报告保留为历史证据，不再对应当前数据）；当前 canonical 是 **`data_15m/` + `15m_1h_m15`**。
> Dashboard 启动：`python3 -m src.dashboard.server --host 127.0.0.1 --port 8123 --no-reload`；默认 `UNARMED`（无 env）；`Arm live trading` → per-symbol `Start Live`。

## Execution core v1

- **open/pending 语义**：open 持仓 = owner，不新开/不反转，只 SL/TP/OCO。**market pending**：新 ENTER cancel 旧 pending + 新 execution_ref；**limit pending**：默认不自动替换，新 ENTER → `pending_limit_hold`，直到 fill / `pending_timeout_min` 撤单；HOLD 保留 pending；旧 pending `cancelled` 不进 actual audit。没有 daily-loss halt。
- **market + limit 入场（2026-12-20）**：`OrderIntent.order_type ∈ {market, limit}`，由策略按每次 intent 决定；release 顶层声明 `order_types` + `default_order_type`（当前 releases 均 `[market]`；B0/旧策略不变；`vp_regime` 仅历史参考、不绑定）。`market` 用 `entry_ref` 作信号参考、实际按市场成交；`limit` 用 `limit_price`（缺省 fallback entry_ref）+ `pending_timeout_min`，触价才 fill、未触价 timeout 取消、部分成交立即撤剩余；`execution` 只按 intent 路由，不按距离自动选 type。`pending_order` snapshot 增加 `order_type/limit_price/pending_timeout_min/expires_ts`（dashboard pending lane 显示 LIMIT / expires）。
- 新 order management 核心（domain naming，不新增 `step4_*`）：`intents.py` / `decision_sources.py` / `brokers.py` / `exit_policies.py` / `paper_broker.py` / `ledger.py` / `reconciler.py` / `execution_runner.py`；live 用 `binance_broker.py` / `live_loop.py`；下单原语复用 `executor.py`（当前 live 仍依赖，**不是 legacy**）。
- `FixedSlTpPolicy` 为 v1 退出策略；不启用旧 BE/trail/partial（旧 exit policy 已删）。
- actual audit：`execution_outcome_audit`（`basis=executed_order`、`counterfactual=false`、`execution_ref`、actual fills/fees）；与 selected `portfolio_outcome_audit` 分开。
- paper replay：`POST /api/paper/replay?symbol=XAUTUSDT`（`run_paper_replay`；**historical replay，不是真钱**；0 LLM；默认 fresh 会重置该 symbol 的 paper ledger/actual audits；**当前无 UI 按钮，仅 API/测试用**）。
- 历史 paper actual（XAUT +1.954R）已归档到 `research/step4/archive/paper_actual_xaut_20261216/`，canonical actual/ledger 归零；`Actual — paper` 不再出现在主 Performance/Audits UI。

## Live A / multi-symbol live

- **无 env gate**：`ENABLE_REAL_LIVE` 已移除；server 启动默认 `UNARMED`；`/live` 点 **Arm live trading**（仅内存，重启自动 UNARMED）解锁 per-symbol **Start Live**；`Disarm` 停所有 loop（不自动平仓）。Start 校验 armed + credentials；`Stop` 只停新决策/新单，不自动平仓；已有 SL/TP/OCO 留在交易所。
- 每个 symbol 独立 `LiveLoop`/Start/Stop；process flock；account 汇总（open risk/notional）；run_id 日志传播；状态快照 no-network；无全局 total risk budget。
- Sizing：`risk base = cap（若设）else account equity`；`risk_usdt = risk base × risk_pct`；cap optional（留空=equity）且同时是 notional cap；min qty/notional 不足直接 skip；risk 默认 0.5%。live 不再有 cap/equity 手动输入；equity 在 Start 和每个 30m cycle 只读获取（不每 15s tick 取；cap 有值仅显示）。
- 真实 canary / forward validation 未开始；已知限制（margin borrow interest 未进 R、pending cancel race、multi-release 真实 priority）见 `live-a-design.md` §4 与 `TODO.md`。

## Dashboard

- 页面：`/overview`（bindings + latest selected/audit + KPIs）、`/live`（per-symbol Live；Arm/Disarm + Start/Stop）、`/decisions`（candidates/selected/suppressed + detail；默认 ENTER）、`/audits`（research counterfactual + Actual executed）、`/performance`（Cumulative performance；按 exit time；Research/Actual）、`/data`（canonical/bindings）、`/logs`（event stream）、`/tools`（position size）。
- API 语义路径：`/api/{meta,bindings,overview,decisions,decisions/{symbol}/{key},audits,audits/run,audits/run-actual,performance,data,live,executions,paper/replay}`；live 操作：`/api/live/{arm,disarm,start,stop,preflight}`；另有 `/api/logs`、`/api/tools/qty`、`/api/client-error`。**不再有 `/api/step4`**，模板/JS 不再有 `*_v2` 命名。
- 说明/QA：`docs/notes/performance-metrics.md`、`docs/notes/live-a-design.md`。

## Logging

- 结构化日志：`data_15m/logs/app.jsonl`；`run_id` / `flow_id` / `request_id` / `execution_ref` / `decision_ref` 贯穿 Step1–4 → execution → audit → dashboard。
- Main 分支旧 VP/结构逻辑参考（只读归档）：[`docs/notes/main-branch-vp-reference.md`](docs/notes/main-branch-vp-reference.md)；
- Macro-VP 15m research（0-LLM; configurable VA/period/band; 结果）：[`docs/notes/main-vp-research.md`](docs/notes/main-vp-research.md)；**VP research candidate（current best）**：[`step4-btc-vp-roleflip-short-4r.md`](research/step4/reports/step4-btc-vp-roleflip-short-4r.md)（research only；非 live）；**720d validation**：[`step4-btc-720d-validation.md`](research/step4/reports/step4-btc-720d-validation.md)（VP 4R 早期 OOS −3.10R，B0 +4.04R）；**VA84 canonical rebuild**：[`step4-va84-canonical-rebuild.md`](research/step4/reports/step4-va84-canonical-rebuild.md)；**Strategy reset (BTC 720d)**：[`btc-trend-pullback-limit.md`](research/step5/reports/btc-trend-pullback-limit.md)（trend asset, long+short, n49 +40.39R, PF1.99, 72h audit horizon, research asset / BTC live binding）；CVD divergence short（**archived**）：[`archive/cvd-divergence-short/report.md`](research/step5/archive/cvd-divergence-short/report.md)；mean-reversion negative：[`mean-reversion-negative.md`](research/step5/reports/mean-reversion-negative.md)；XAUT VP hybrid candidate（current best）：[`step4-xaut-vp-ema-union-poc-short.md`](research/step4/reports/step4-xaut-vp-ema-union-poc-short.md)（n35 +20.17R；research only）；earlier：[`step4-xaut-vp-ema-poc-short.md`](research/step4/reports/step4-xaut-vp-ema-poc-short.md)（n23 +16.23R）；v1 RR2：[`step4-btc-vp-roleflip-short-v1.md`](research/step4/reports/step4-btc-vp-roleflip-short-v1.md)；
- 设计/事件目录：`docs/notes/logging-design.md`；查询：`python3 scripts/log_query.py --flow req_... --json` / `--run_id` / `--execution-ref`；dashboard `/logs`（Flow/Run 列）。

## 目录

- `config/` — 主 binding、releases、执行/观察配置、timeframe profiles
- `src/` — 当前 0-LLM 链路（Step1–4 + execution + live + dashboard）；旧 code 已清
- `research/step4/` — 研究证据：`configs/`、`reports/`、`base/`、`grid15m/`、`archive/paper_actual_xaut_20261216/`；索引 [`research/step4/README.md`](research/step4/README.md)（`step4_` 是 workflow 阶段名，**不删**）
- `data_15m/` — **canonical 15m root**（gitignored；BTC 360d 34,564 obs / XAUT 24,332 obs；`history/` 实际 15m/1h raw JSONL；旧 30m data 已删除）
- `research/step4/archive/logs-30m-20261220/` — 旧 30m live/pilot 日志归档
- `docs/notes/` — 当前设计/冻结/研究文档；历史/已废弃文档在 `docs/archive/legacy-2026-12/`
- `scripts/` — 当前 Step4 研究/审计 + 运维脚本；`step4_*` 为研究脚本；**新策略研究统一用 `scripts/research_audit.py`**（one-position + 显式 timeout + dev/val/full + MD/JSON/CSV；stateful 用 `--sequence-strategy`；见 [`docs/notes/research-harness.md`](docs/notes/research-harness.md)）
- `tests/` — 228 tests

## 文档入口

**当前**
- [Live A 设计/实现 + 已知限制](docs/notes/live-a-design.md)
- [Multi-symbol live](docs/notes/multi-symbol-live.md)
- [Order management architecture & naming](docs/notes/order-management-architecture.md)
- [Logging design / event catalog](docs/notes/logging-design.md)
- [Performance metrics — R / cumulative / USDT](docs/notes/performance-metrics.md)
- [Live operations — terminal start/stop, caffeinate, overnight checks](docs/notes/live-operations.md)
- [Decision grid / 15m pilot](docs/notes/decision-grid.md)
- [Step4-BTC v1](docs/notes/step4-btc-v1.md) · [Step4-XAUT v1](docs/notes/step4-xaut-v1.md) · [Step4 research archive index](research/step4/README.md)
- [TODO / 下一步](TODO.md)

**历史 / 已被替代（只读参考）**
- [Step1–4 review 2026-12-19](docs/notes/step1-4-review-2026-12-19.md)（当时状态；已被 live/execution 实现超越）
- [Execution actual v1（Phase 2a paper）](docs/notes/execution-actual-v1.md)（Live A 之前的阶段记录）
- [Dashboard 10/10 roadmap](docs/notes/dashboard-10-roadmap.md)（计划；大部分已实现/已清理）
- [Legacy cleanup audit](docs/notes/legacy-cleanup-audit-2026-12-19.md)（清理记录）
- [Step4 interface contract](docs/notes/design-step4-interface-contract.md) · [Step4 strategy_decision 设计草案](docs/notes/design-step4-strategy-decision.md)（v0.2 `vp_regime` 时期）
- [Step2 Observation 设计](docs/notes/design-step2-observation.md)（Step1/2 规格；Step3/LLM/snapshot 部分已过时）
- [docs/archive/legacy-2026-12/](docs/archive/legacy-2026-12/)（旧架构/实验/冻结前文档）

- **2026-12-21**: BTC live binding set to `trend_pullback_limit` / `btc_trend_pullback_limit_r1`; research/audit horizon set to **72h**; live no position timeout (SL/TP only); production evaluator parity 69/69; no orders started; paper replay pending. CVD short archived.

- **XAUT reset (2026-12-21)**: XAUT Trend Pullback Short (short-only, limit EMA21, 5ATR stop, 72h research horizon): n49 +32.72R, PF1.95, DD−11.06; research only, no XAUT live binding change. Report `research/step6/reports/xaut-trend-pullback-short.md`; mean-reversion negative `xaut-mean-reversion-negative.md`.

- **XAUT mean-reversion assets (2026-12-21)**: VAL Reclaim Long (n45 +13.565R, PF1.49) and VAH Rejection Short high-win (n22 +5.164R, win63.6%); research only; no XAUT live change. Reports in `research/step6/reports/`.

- **2026-12-21**: XAUT live binding set to two Step6 assets (Trend Pullback Short priority 10 + VAL Reclaim Long priority 20; one-position/priority); production parity 2957/2957 + 559/559; no live start/orders; paper replay pending. VAH Rejection Short not bound.

- **Live rollout plan (2026-12-21)**: `docs/notes/live-rollout-plan-2026-12-21.md` — 2 symbols / 3 strategies; preflight OK; no live start/orders; paper replay pending.

- **Data cleanup (2026-12-21)**: old VA68 + partial/old-profile roots (`data_15m_va68_obs`, `data_15m_720d_va68_obs`, 11.8G) deleted per user request, no backup; see `docs/notes/data-cleanup-2026-12-21.md`.

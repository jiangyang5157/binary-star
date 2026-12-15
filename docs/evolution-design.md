# 进化（Evolution）设计 · v1

> 状态：final（2026-12-15）· 实现：`src/stages/patch.py` + `src/pipeline/evolution.py` + `src/pipeline/symbol_exit_patch.py`；
> 面板：Run 页 Evolution 区（`src/dashboard/static/run.js`、`templates/run.html`）。
> 相关：`backtest-sop.md`（操作步骤）、`data-sop.md`（产物布局）、`operations.md`（页面说明）。

## 0. 一句话

**Evolution = 两个入口、一个评估器**：
- **网格搜索**（0 LLM）：你或 LLM 给参数网格 → 本地确定性模拟枚举候选 → train 选优 → test 验收；
- **LLM 复盘提议**（1 次文本 LLM）：LLM 读 **train-only** 证据 → 输出诊断 + 参数网格/候选 → 白名单校验 → 交同一个评估器核对。

**LLM 只出假设，回测当裁判；只出报告，写回由你看完报告后确认**；read 固定不动（不重调 LLM）。
不做的（v1 非目标）：多 symbol 一次进化、代码级改动自动应用、prompt/model A/B（重读）、自动迭代循环、
walk-forward/多折验收、`partial_tp` 进网格、未确认自动写回。

## 1. 原则

1. **证据与评估同源**：给 LLM 的证据（train 逐笔/聚合）与评估器 `baseline` 用同一 selection、同一 split、同一 order/result 派生。
2. **holdout 干净**：LLM 只看 train；test 只用于本地验收 + 报告（候选由 train 挑，test 只验收——和网格模式同一纪律）。
3. **同版本**：一个 symbol、一个目标策略、同一份当前 exit policy 的 audit（key 强制）；策略/read/distill/decision 版本靠
   「当前版本过滤 + 全量刷新提示」保证。
4. **白名单是安全边界**：LLM/网格参数都过 schema（key、类型、域、规模）；未知 key 拒绝；LLM 输出不直接写 config；apply 写盘前再按 schema 校验一次。schema 的 `why` 记录域的依据（防呆护栏、非统计证明）。
5. **可解释、可复现**：报告记录 mode/source/参数覆盖/对比/下一步；LLM 模式另存 `advice/<run_id>.json`（prompt、响应、校验、hash）。
6. **小步、可停、默认不写回**；LLM 模式显式确认（1 次文本 LLM）。

## 2. 边界与选择集（与实现同口径）

| 维度 | 规则 |
|---|---|
| symbol / 目标策略 | **各 1 个/次**（exit hash、raw、动作都按 symbol；候选只重算目标策略 action，其它策略已存 action 固定） |
| 范围 | `From/To` 或全量（Backtest 窗口可带入）；按 ts 时间序 **train 70% / test 30%**；**先过滤后切分** |
| decision 选择 | 每 ts 最新，且必须是**当前版本**：`strategies == strategy_versions(default_strategies)`、read 的 `model/prompt_hash/visual_hash/read_version`、`distill_version`（有记录时）、`decision_version`；否则记 `skipped_stale` 跳过 |
| 窗口完整 | `window_at`/read/feature 缺 → 记 `skipped_window` 跳过（不再静默丢） |
| audit 口径 | 当前 `exit_policy_hash` + `AUDIT_VERSION` 的 audit；缺则按当前 exit policy 现算（baseline 现做的就是）；`tp/sl/no_fill` 进 resolved；`no_fill` 计 resolved 不计 closed/胜率；`open/pending` 只计 orders；HOLD 只计 decisions |
| 门槛/验收 | `fitness = total_r`；`fills < min_fills` → 不可选；`test fitness > baseline_test + margin` → accepted；`test fills < min_fills_test` → 不可选。默认 `min_fills=5 / min_fills_test=2 / margin=1.0`（UI 高级可调） |
| 样本脆弱 | `test fills < 5` 或 `train fills < 10` → 报告 `fragile=true` + 黄条提示（结论仅供参考） |
| 刷新纪律 | `skipped_stale > 0`：UI 黄条 + 「去全量刷新」（勾全量 → Backtest 窗口预检）；**不自动刷新**（read 旧会触发 LLM，必须让你看到预估）；stale 全被过滤 → 明确报错 |
| 跳过/通知 | 报告与 `/api/patches` 预览使用同一套过滤（`query.selection_health` + `window_readiness` 与 `window_at` 同口径） |

selection 预览返回：`decisions(usable) / orders / audits / closed / orders_unresolved / total_decisions / range_decisions /
skipped_stale / skipped_window / range / split{train,test,train_closed,test_closed} / min_fills / min_fills_test / exit_policy_hash / versions`。

## 3. 两种模式

### A. 网格搜索（`mode=grid`，默认；0 LLM）
- **无默认网格**：必须自己填策略网格和/或 exit 网格（**至少一个参数**，否则校验拒绝：`网格为空：至少填一个策略参数或 exit 参数（不再有默认网格）`）；
  枚举候选（合并上限 120）；`source="grid"`。只填 exit 网格（`grid={}` + exit）也可以。
- 校验：key ∈ schema、值 ∈ 域/枚举、策略网格 ≤5 维、exit 网格 ≤3 维、每维 ≤6 值、合计组合 ≤60；
  未知 key 直接报错（修掉旧版「网格 typo 静默无效」的坑）。
- `/api/patches` 不再返回 `default_grid`（只返回 `grid_limits`）；UI 网格编辑器初始为空，`带入网格`（仅 LLM 模式报告上有）才会填。

### B. LLM 复盘提议（`mode=llm`，`--llm-propose`；1 次文本 LLM）
1. 同 A 选 selection → 切 train/test → 算 baseline（含逐笔 collect）。
2. 拼证据/prompt → 1 次文本 LLM（`response_json=True`，temp 0.2，无图；解析失败重试 1 次）。
3. 校验输出 → `grid`/`exit_grid`/`candidates` → 与（若勾选对照的）手填网格一起进同一个 `_eval`。
4. 报告写 `proposal`（diagnosis / grid / exit_grid / grid_notes / candidates / rejected / model / prompt_hash /
   evidence_hash / advice_ref / elapsed_ms）+ 候选 `source`（`llm_grid` / `llm_candidate` / `grid`）+ `chosen_source`。
5. `grid` 为空且无 candidates = "样本不足/不建议调参"：**不算失败** → 报告保留诊断、`candidates=[]`、`chosen=null`、
   `accepted=false`、`reason="no valid candidates: …"`；不写回。
6. LLM 不可用 / JSON 坏（重试后）/ 整组被拒且无候选 → 作业失败并给明确信息，不影响网格模式。
7. **对照手填网格**：`include_grid`（UI 复选框，**默认不勾**）；勾选时把当前网格候选（≤60）一起评，同一报告按来源对比。
   不勾时手填网格不参与（也不发给 LLM 当网格）。**勾对照要求网格非空**（空网格 → 校验报错，不调用 LLM）；
   LLM 模式本身**不需要**手填网格。

### 给 LLM 的输入（自动拼装，详见 `config/prompts/evolution_advice.md`）
- 任务 + 本次评估协议（split / fitness / 门槛 / accept 规则 / 样本数 / **test 结果不提供**）；
- 参数白名单/域（`config/strategies/<name>/schema.yaml` + `config/exit_policy_schema.yaml`）+ 当前生效 exit 值与来源；
- 源码：目标策略 `strategy.py`、`src/pipeline/arbitrate.py`、`src/stages/simulate.py`、`src/execution/exit_policy.py`、
  当前策略 config、`config/execution.yaml`；其它策略只给 config + version（不调）；
- 证据（**train-only**）：用同一 baseline 结果派生 —— 样本/范围/门槛/exit 来源 + baseline train 摘要 +
  聚合（方向 / 策略 / macro / confidence / 全部决策含 HOLD / 出场分布 / no_fill 的 entry 距离 / HOLD 原因 Top）+
  逐笔订单表（≤120 行，含 `d_micro/d_macro` = entry 距决策时价 ATR、`mae/mfe/bars_to_fill/bars_held`）+
  HOLD 决策表（≤80 行，含各策略 reason）+ 最近 4 次 patch 摘要（含上次 LLM 诊断/网格，避免重复失败方向；
  **只含 train 表现**——不含 test 结果/是否采纳，防 holdout 泄漏；`format_history` 已按此实现）；
- 不给：test 逐笔/结果、原始 audit/read JSON、forward bar、其它 symbol、其它策略源码。

### 输出契约（与 `--grid` 同构）
```json
{
  "diagnosis": "2–4 句中文：train 上为什么亏/不成交，引用证据数字",
  "grid": {"structural_buffer_atr": [0.5, 0.75, 1.0], "target_source": ["macro", "micro"]},
  "exit_grid": {"trail_distance_r": [1.0, 1.5]},
  "grid_notes": "为什么选这些维度/取值（1–2 句）",
  "candidates": [{"strategy": {"min_rr": 1.5}, "exit": {}, "rationale": "可选，≤5 个"}]
}
```
- `grid` 必填（可为 `{}` = 不建议改参数）；单值维度 = 具体候选；`exit_grid` 可空；`candidates` 可选（≤5，delta 覆盖，非空）。
- 校验失败项记 `proposal.rejected`（kind=grid|candidate，带原因）；规模：策略 ≤5 维/每维 ≤6 值、exit ≤3 维、合计 ≤60；
  候选与已有候选重复 → 跳过并记录；总候选上限 120（超出截断并记录）。

## 4. 评估 / 验收（两模式共用）

- baseline = 当前配置（已存 chosen order + 当前 exit policy 的 audit 或现算）；候选 = 目标策略参数覆盖 + 其它策略已存 action
  仲裁 + exit 覆盖模拟（同一份 cached read/feature/forward；`TAKER_FEE=0.0004`；限价等成交窗口 2h=8 根 15m）。
- train 上按 `fitness = total_r` 降序（稳定排序）选 `chosen`；`test` 只评 chosen；
  `accepted = (test fitness > baseline_test fitness + margin) and test fills ≥ min_fills_test`。
- `chosen_source`：`grid` / `llm_grid` / `llm_candidate`；candidate 带 `rationale`（若 LLM 给了）。
- `fragile` + 样本偏少提示；`thresholds` 写进报告。

## 5. 写回（report-first / apply-separate）

**运行永远只出报告、不改配置**。你读完报告后：
- `ACCEPTED` 报告上点 **「应用采纳（写回配置）」**（`POST /api/patches/{symbol}/{run_id}/apply`）；
- `REJECTED` 无按钮（放弃 = 不应用，报告留历史：`ACCEPTED·未写回` / `ACCEPTED·已写回` / `REJECTED` / `NO PROPOSAL`）；
- CLI 保留 `--apply`（跑完立即写，脚本用）；`patch_selection(..., apply=True)` 等价。

**写回内容与作用域**（`apply_overrides` / `apply_patch_report`）：
- 策略覆盖 → `config/strategies/<name>/symbols/<SYMBOL>.yaml`（**仅该 symbol**；生效值 = `config.yaml` 全局默认 ⊕ 该覆盖；行级 patch 保注释；**不改**全局默认）；
- **写盘前二次校验**：`apply_overrides` 先用 `clean_overrides` 按 schema 校验 chosen/patch 的 strategy + exit 覆盖；未知键 / 类型 / 域 / 枚举不符 → `ValueError("写回前校验失败：…")` 且**不写任何文件**（防手改/异常 report；`enabled`/`allowed_macro`/`partial_tp` 不在白名单会被拒）；正常网格/LLM 报告已校验过，结果不变；
- exit 覆盖 → `config/symbols/<SYMBOL>.yaml` 的 `exit_policy`（**仅该 symbol**；行级 patch 保注释，支持 `exit_policy: {}` 展开、
  嵌套 `trail.start_r / distance_r`；**绝不改** `config/execution.yaml` 全局默认）；`old` 取 **effective** 合并值
  （global ⊕ symbol override），写出 old→new + `scope: "symbol:<SYM>"`；
- 写后回读校验（策略 reload；exit `load_exit_policy` 等价校验 + 未改键不变；失败回滚并报错）；
- `applied = {strategy:{k:{old,new}}, exit:{k:{old,new,scope}}, files, new_strategy_version, new_exit_policy_hash, applied_at, apply_mode, scope}`；
- **apply 前安全校验**：报告必须 `accepted=true`、`applied` 为空；当前策略版本 & 当前 exit hash 必须与报告评估时一致
  （否则 409「配置自评估后已变化，请重新运行进化后再应用」）；无实际改动 → 409「无需写回」；mock 数据根拒绝写回（400）；
- 写回后：策略/exit hash 变 → 选择集 stale / 该 symbol audit 失效 → 下一步：**全量 计算（0 LLM）→ 审计 → 再进化**；
- 回滚：`git checkout config/` 或按 `applied` 的 old 值改回。

## 6. 报告 / 产物 / API / UI

- `patch/<run_id>.json`：`run_id / symbol / strategy / created_at / mode / grid_source / grid / exit_grid / include_grid /
  selection{...} / thresholds / split / baseline / candidates[{source,strategy,exit,rationale?,train,fitness}] / candidate_count /
  chosen / chosen_source / test_result / accepted / fragile / reason / patch{strategy,exit_policy} / applied / proposal? / elapsed_ms`。
- `advice/<run_id>.json`（LLM 模式）：`model / attempts / prompt_hash / evidence_hash / prompt_chars / elapsed_ms /
  exit_policy_hash / thresholds / selection(used/keys/skipped) / prompt_text / raw_response / parsed / validated`。
  `<SYM>/advice/` 独立目录（不进 patch 列表）。
- API：
  - `GET /api/patches/{symbol}?ts_from=&ts_to=` → 历史 + selection 预览（同口径过滤/跳过/门槛/exit hash/versions）；
  - `POST /api/jobs/run?kind=evolve&...&mode=grid|llm&min_fills=&min_fills_test=&include_grid=1`（只出报告；不传 apply）；
  - `POST /api/patches/{symbol}/{run_id}/apply` → `{ok, run_id, applied}`；错误 400/404/409 带中文 `detail`；
  - CLI：`patch SYMBOL --strategy ... [--from --to | --all] [--grid JSON] [--exit-grid JSON]
    [--llm-propose] [--eval-grid] [--min-fills N] [--min-fills-test N] [--apply]`。
- UI（Run 页 Evolution 区）：两 tab（`网格搜索（0 LLM）`｜`🤖 LLM 复盘提议（1 次 LLM）`）；共享 Symbol/Strategy/From-To/
  高级（min_fills/min_fills_test）；选择集块（可用/总/旧版本/窗口不足/train·test 已结算/门槛/exit hash；stale/零样本/样本偏少
  提示 + 「去全量刷新」）；网格编辑器（策略 / exit；**无默认网格**，初始为空；网格模式要求至少一个参数，否则运行按钮禁用 + 点击提示；
  勾对照需非空网格）；LLM tab：证据范围说明 + 「同时评估当前网格（对照）」（默认不勾）+
  运行按钮（确认框注明 1 次 LLM / 范围 / 切分 / 对照 / 只出报告）；报告：verdict + 中文结论 + 来源 + `选择：` + 样本脆弱 +
  LLM 诊断/提议网格/被拒提议/带入网格 + 参数覆盖 + 基线 vs 候选（train/test）对比表 + 候选排名（来源列）+ 下一步
  （ACCEPTED：应用采纳按钮；写回后显示 old→new / 文件 / 新 hash；REJECTED：未改动配置建议）；历史（模式/状态徽章、当前高亮、查看切换）；
  Backtest 窗口 `▶ 运行进化（窗口）` 跟随当前模式（只出报告，LLM 模式确认框注明 1 次 LLM）。

## 7. 测试 / 验收

- `tests/unit/test_patch_evolution.py`：schema 校验（未知 key/域外/规模/单值=1 候选/partial_tp 不调）；选择集版本过滤 +
  跳过计数（构造 stale strategy/read/decision_version、缺 feature；预览与 patch 同口径；全 stale 报错）；`window_readiness`
  与 `window_at` 一致；网格模式报告/门槛/脆弱；fake LLM 提议（1 次调用、来源/去重/被拒、prompt 不含 test 结果、含源码与
  per-symbol exit 来源、advice 落盘）；include_grid 对照；LLM 失败重试/空网格/超规模；写回（策略 per-symbol 覆盖+exit、**写盘前 schema 二次校验**、old→new、注释保留、
  仅影响该 symbol、global 默认不变、只 exit 可写、幂等/已写回/rejected/配置已变/无改动/mock 拒绝、apply 端点）。
- `tests/unit/test_dashboard_flow.py`：`/api/patches` 预览新字段与范围；`_job_cmd`/`/api/jobs/run` 的 mode/min_fills/include_grid 参数。
- `tests/unit/test_dashboard_js_runtime.py`：RUN/BACKTEST/EVOLUTION harness（两 tab、LLM 运行 URL/确认、诊断/提议网格/来源列/
  带入网格、stale 警告与去全量刷新、门槛改动提示、apply 流程与状态、历史徽章、模板结构）。

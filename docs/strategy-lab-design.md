# 策略生成（Strategy Lab）设计 · 未来（未实现）

> 状态：**设计稿 / backlog**（2026-12-15 定稿；当前未实现）。前置：Evolution v1 已实现（参数网格 + LLM 提议，
> 见 [`evolution-design.md`](evolution-design.md)）。本文回答：**未来能不能让 LLM 写策略、自动评估循环直到"好"？**
> 结论：可以分三阶段做，但"自动循环到 accepted"必须改成"LLM 只提假设、机器在 train/val 上迭代、test 只在最后验一次、人 review 后才启用"。

## 0. 一句话

- **能做的**：LLM 产出候选策略（阶段 0 = 参数网格；阶段 1 = 参数化策略模板/受限 DSL；阶段 2 = 自由 Python 代码）→
  机器在**同一份 cached read+feature+raw** 上做确定性评估 → 把反馈给 LLM 迭代 → 外层留出 test 只验一次 → 人工 review → 落成新策略/参数（默认禁用）。
- **不做的**：LLM 自动启用/上线；把 test 结果给 LLM；"循环到 accepted 为止"；LLM 直接改现有策略或 live 配置；
  未经沙箱执行任意代码；跳过人工代码 review。

## 1. 现状可复用的零件

| 零件 | 现状 | 在 Lab 里怎么用 |
|---|---|---|
| 策略接口 | `Strategy.evaluate(ctx: MarketContext) -> Action`；`ctx` = `symbol/raw(有界窗口 ≤ ts)/features/read`；`Action(direction, order=OrderPlan(direction,kind,entry,tp,sl), reference_price, meta={"reason"})` 或 `Action.hold(id, reason)` | 生成物统一实现这个接口（阶段 1 模板也产出 `Action`） |
| 仲裁 / 执行 | `src/pipeline/arbitrate.py`：丢 HOLD → 按 RR 降序取一；exit policy 独立（breakeven/trailing/partial） | 候选策略与现有策略 action 一起仲裁 → 模拟；exit 不重造 |
| 版本/缓存 | `strategy_hash = AST + config`（`src/strategies/base.py`）；新版本 → 新 `decision_key`（**read 复用 0 LLM**）；audit 按 exit hash；旧产物留档 | 生成/改代码自动版本化，可回滚；落盘后全量 decision/audit 只是 0 LLM 重算 |
| 评估器 | `src/stages/patch.py::_eval`：cached read+feature+raw → 重算 action → 仲裁 → 模拟 → summary；train/test 切分；`min_fills`/`min_fills_test`/`margin`；`fragile` | Lab 候选评估直接复用（ctx 只加载一次；145 ts ≈ 45s，之后每候选 1–2s） |
| LLM 调用 | `src/pipeline/evolution.py::propose()`：1 次文本、JSON、解析失败重试 1 次；`advice/<run_id>.json` 存 prompt/响应/校验/hash | 生成循环的每次调用复用同一套记录与重试 |
| 约束/校验 | 参数白名单 `config/strategies/*/schema.yaml`、`config/exit_policy_schema.yaml`；`validate_manual_grid`/`validate_proposal` | 阶段 1/2 的 spec/代码校验沿用"白名单是安全边界"原则 |
| 报告/UI/作业 | 报告-first + `应用采纳`（per-symbol 策略覆盖 + per-symbol exit；global 默认不改）；`/api/jobs/run` 子进程 + Stop；`--no-reload`；`advice/` 原始记录 | Lab 报告/审阅/审批沿用同一交互；生成循环作为可 Stop 的后台 job |
| 数据 | `backtest/` 真实数据根；cached read 是唯一贵产物；已有 3 天 BTC 样本（145 决策 / 27 单） | 阶段 2 前需先扩样本（见 §2） |

## 2. 数据与验证纪律（跨阶段，最重要）

1. **三段切分**：selection 按时间序切 **train / validation / test**（如 70 / 15 / 15）。LLM 只看 train（+ 它自己生成物的 train/val 反馈）；
   **test 只在最后对最终选定的一个候选验一次**——不能"没过 test 就改代码再来"，否则 test 被用成训练集。
2. **多重检验**：每轮生成都是在同一数据上多试一次。报告必须写清**总试验次数**（候选数 × 轮数 × 历史轮数）；候选越多/轮数越多，accepted 越可能是运气。
   早期做法：门槛随试验数收紧（如 test 需 > 基线 + margin(试验数)）并在报告标 `n_trials`；正式做法：walk-forward / bootstrap / deflated 指标。
3. **最小样本**：早期 OOS 成交 ≥30 笔、且跨 ≥2 个 symbol；正式 ≥100 笔、跨多 regime（TREND/RANGE/CHAOS 都有成交）。
   当前 3 天 BTC 只有 16 笔已结算（test 4 笔）→ **只够验证流程，不够发现策略**。
4. **"好"的定义**：不只看 `total_r` —— 加 avg_r / median / 去掉最好 3 笔后仍为正 / profit factor / 最大回撤（R）/ 最长连亏 / 分 regime 稳定性 / 交易数；
   避免"少数大赢家撑起 total"。
5. **数据前置（阶段 2 门槛）**：建议 30m 网格 × 2–3 symbol × **4–8 周**（4 周 ≈ 672 决策/symbol，OOS 可到几十~上百单），且覆盖至少一轮趋势 + 一轮震荡。
   阶段 1 至少 2–4 周；阶段 0 可在 1–2 周后开始认真看。
6. **给 LLM 的证据必须 train-only**：patch 历史摘要也不得带 test 结果 / accepted（否则多轮即泄漏）。当前 `format_history` 曾带
   `baseline_test_total_r / chosen_test_total_r / accepted / applied` → **已修为只给 train 表现**（见 §8 完成项）。

## 3. 阶段 0：LLM 自动多轮提议（参数网格循环；0 代码执行）

**目标**：把"人手动点 N 次 LLM 提议"自动化：REJECTED / 不满意 → 把 **train 诊断 + 上次网格与 train 结果 + 被拒原因** 喂回 LLM 再提 → … → 最多 N 轮；
**test 全程不给 LLM，只在最后对最终候选验一次**。
- 输入：当前 LLM 证据（§evolution-design）+ 历史摘要（train-only，含上次 diagnosis/grid/train 结果/被拒项）。
- 每轮：LLM → 校验 → 候选入池（跨轮去重；`source=llm_grid / llm_candidate`；记 `round`）→ 在**同一份 ctx** 上评估 train（复用内存 ctx）；
  维护"全局最优 train 候选"（`min_fills` 门槛；平手按候选数/参数少优先）。
- 结束条件：达到 `rounds`、LLM 返回空网格（样本不足/不建议调参）、候选总数达上限（如 120）、用户 Stop、或连续 K 轮 train 无提升。
- 最终：对全局最优 train 候选在 test 上**评一次** → `accepted`（同现有规则 + `margin`，可选按试验数收紧）→ 报告。
- 报告/产物：`patch/<run_id>.json` 增 `rounds: [{round, diagnosis, grid, exit_grid, candidates, rejected, best_train}]`
  与 `n_trials`；`advice/<run_id>_r{i}.json` 每轮原始记录；UI：轮数输入（默认 1–3）、进度（`第 i/N 轮 LLM…`）、Stop、报告里按轮折叠诊断。
- 成本：`N` 次文本 LLM（~40s/次）+ 一次 ctx 加载 + 候选评估（秒级/轮）。风险低（只有参数白名单 + 数字域）；**不写代码、不自动启用**。
- 实现要点：把 `patch_selection` 里的 ctx 加载/`_eval` 抽成可复用 session（一轮只加载一次）；候选池跨轮去重；`format_history` 用 train-only 版。

## 4. 阶段 1：参数化策略模板 / 受限 DSL（LLM 写"规则配置"，不写代码）

**目标**：让 LLM 能提出"新规则/新策略想法"，但产出仍是**可校验、可解释的配置**，不执行任意代码。
- **策略模板**（我们写、review 过、带版本）：如 `vp_template`（趋势回调/区间 fade 的统一骨架）、`breakout_retest_template`、
  `momentum_template` 等；模板定义"可配置槽位"：
  - `regime_gate`：`allowed_macro` 等；`direction_mode`（顺 macro / 逆 macro / 仅 extreme）；
  - `entry`：结构位类型（poc/vah/val/hvn/lvn/edge…）、`edge_zone_atr`、`require_close_confirm`、`max_entry_distance_atr`、`kind`（limit/market）；
  - `filters`：`min_rr`、`min_sl_atr`、`min_va_atr`、`quality_lookback_bars`/`quality_tolerance_atr`、置信度门槛等；
  - `stop / target`：`structural_buffer_atr`、`atr_mult`、`target_source(macro|micro|atr_mult)`；
  - exit 覆盖仍走 per-symbol exit 网格。
- 或 **受限条件 DSL**：`entry = ALL(macro in {..}, micro matches {..}, dist_to(level) <= x, close > open, ...)`，
  allowlist 的原子（特征字段/结构位/比较/算术/布尔/极少量函数）；机器解释执行（无任意循环/IO/反射/随机）。
- **LLM 输出** = `{template: "vp_template", spec: {...}, rationale, diagnosis}`（JSON）；校验：模板存在、槽位/枚举/域合法、规模上限；
  评估：模板+spec 实例化为候选 `Action`（与现有策略一起仲裁）→ train/val 反馈迭代（同 §2 纪律）→ test 一次 → 人工 review spec（可读！）→
  落成 `config/strategies/generated/<id>.yaml`（含 `template`+`spec`+`enabled:false`）或独立策略目录；`strategy_hash = 模板 AST + spec` 自动版本化；
  全量 decision/audit（0 LLM）→ 观察。
- 优点：零代码执行风险；可解释、可回滚、可批量；LLM 的创造力用在"选模板 + 组合条件/参数"。
- 局限：只能表达模板能表达的策略族；模板覆盖度决定上限（可由人定期加模板）。
- 工作量：中—大（模板引擎 + spec schema + registry + 评估接入 + UI/报告 + 测试）。

## 5. 阶段 2：自由 Python 策略代码（沙箱 + 人工 review）

**目标**：LLM 写新策略代码（`evaluate(ctx) -> Action` 或 `def evaluate(ctx, cfg)`），机器沙箱评估 + 迭代，**人读代码后**才落盘启用。
- 流程（`strategy_lab` job）：
  1. 生成：LLM 输出 `{code, rationale, changes, expected_effect}`；提示里给：接口与数据 schema、现有策略源码（vp_trend/vp_range）当范例、
     证据摘要（分 regime/MAE/MFE/no_fill/HOLD 原因/亏损样例）、上一轮代码 + 评估反馈（**只含 train/val**）。
  2. 静态校验/沙箱（见 §6）：AST 白名单、禁 import/IO/dunder/反射/随机/时间；输出必须是合法 `Action`。
  3. 评估：同一份 ctx 缓存；候选策略 action + 其它策略已存 action → 仲裁 → 模拟；train/val 指标 + 分 regime + 交易样例；
     反馈给 LLM 迭代（最多 N 轮，候选池跨轮去重/记录 `n_trials`）。
  4. 最终：全局最优候选在 test 上验一次（walk-forward 可选：多折各验一次）；报告完整 scorecard（交易数、total_r/avg_r/median/去头尾、回撤、连亏、分 regime、分 symbol）。
  5. 人工 review：代码 diff、逐行读懂、确认无硬编码/无前视/逻辑合理；在 Lab 报告里 approve/reject。
  6. 落盘：生成 `src/strategies/<new>/strategy.py` + `config.yaml`（`enabled: false`）+ `schema.yaml` + 单测；全量 decision/audit（0 LLM）→
     小仓 dry-run 观察 → 人工启用；回滚 = 改回 enabled/删目录/旧产物仍在。
- 产物：`lab/<lab_id>/`：每轮 prompt/response/code/校验/scorecard/错误；报告 `lab/<lab_id>/report.json`；审阅记录。
- 工作量：大（沙箱、循环编排、指标、多折、review 流程/UI、测试与文档）。前置：阶段 1 经验 + §2 数据门槛。

## 6. 沙箱与安全边界（阶段 2 核心）

- **永不**在 dashboard / live 进程内直接执行 LLM 生成的代码。
- 隔离：独立子进程（`python -I` 类干净环境；空 cwd/临时目录；不传 `.env`/密钥；无网络：`sys.addaudithook` 拦 `socket`/`open`/`subprocess`/`import` 等；
  资源限制：timeout（如 5s/候选，145 ts 内存评估整体 ≤60s）、内存上限、无写文件权限）。
- 代码限制：AST allowlist（只允许函数定义/赋值/if/for（有界）/算术/比较/布尔/下标/字面量/白名单函数调用）；
  禁止：`import`（所需符号由包装器注入）、`class` 定义（由包装器提供 `Strategy` 壳，只让写 `evaluate`）、dunder 属性、`exec/eval/compile/open/__import__/getattr/setattr/globals/locals/vars`、
  `random/time/datetime`（确定性）、`while True` 无界循环。
- 输出校验：`Action` 类型；`OrderPlan` 字段有限数值；`direction ∈ {LONG,SHORT}`；`kind ∈ {limit,market}`；多/空头 sl<entry<tp 关系；
  risk>0；entry 距参考价合理范围（如 ≤10 ATR）；`meta.reason` 字符串；不合法 → 丢弃候选 + 反馈给 LLM。
- 前视/泄漏：`ctx` 本身有界（≤ ts）；沙箱禁 IO/import 后无法越界取数；仍人工读代码确认（如遍历 `ctx.raw` 的未来 bar？raw 窗口本身 ≤ ts，但代码可能用 `raw.micro[-1]` 等，需 review 语义）。
- 其它：候选策略与现有策略共存（RR 仲裁可能被新策略"挤出"或不成交）；评估时同时报告 "候选单独" 与 "加入组合" 两种口径；新策略默认 `enabled: false`。
- 审计留痕：每次生成/评估/审批记录 model、prompt_hash、code_hash、n_trials、数据范围、versions；可复现（同一份 read + 代码 → 同一结果）。

## 7. 报告 / API / UI 草案（未来）

- CLI/API：`strategy_lab`（或 `patch --llm-propose --rounds N` 用于阶段 0）；`/api/jobs/run?kind=evolve|lab`；`/api/lab/{symbol}` 列表/报告/approve。
- 报告字段（Lab）：`{lab_id, symbol, template|code, rounds[...], n_trials, split{train,val,test}, baseline, chosen, scorecard{per_symbol, per_regime, drawdown, ...},
  verdict, review:{status, reviewer, notes}, artifacts}`。
- UI：Run 页新增 `Strategy Lab` 卡（或 Evolution 第 3 tab）：目标（参数/模板/代码）、轮数、样本范围、候选表（含 train/val/test 分列与来源/轮次）、
  代码/spec 查看与 diff、scorecard、Approve/Reject、历史与回滚；报告-first（不自动改配置/代码）。
- 不变量：运行只出报告；写回/落盘要人工确认；mock 根拒绝写回；test 结果不在 LLM 可见证据里。

## 8. 实现顺序与验收

**近期（不阻塞，建议先做）**
- [x]（2026-12-15 已完成）`format_history` 改为 **train-only**：给 LLM 的历史摘要去掉 `test` 结果 / `accepted` / `applied`，只留 train 表现 + 网格 + 诊断 + 被拒项；`format_evidence` 历史行同步；测试断言 prompt 无 test 数值/ACCEPTED。→ 这是多轮/自动循环不泄漏 holdout 的前提。
- [ ] 阶段 0：ctx session 复用 + `--llm-propose --rounds N`（跨轮候选池、`n_trials`、每轮 advice、报告 rounds、UI 轮数/轮次/Stop）+ 测试。
  验收：N=2 时最多 2 次文本 LLM（空网格/Stop 可提前结束）；跨轮去重；test 只评一次；报告含每轮诊断与 train 结果；无 test 泄漏；uvicorn 无关。
- [ ] 数据扩样：`backtest/` 补到 2–4 周 × 2–3 symbol（30m），并记录 regime 覆盖。

**中期**
- [ ] 阶段 1：模板引擎 + spec schema + registry + 评估接入 + LLM 提议 spec 循环 + UI/报告；验收：非法 spec 拒绝率、可解释性、train/val/test 纪律、
  人工 review 后落盘 `enabled:false`、全量 decision/audit 0 LLM。
- [ ] 指标升级：scorecard（avg_r/median/去头尾/回撤/连亏/分 regime/分 symbol）+ 可选 walk-forward。

**远期**
- [ ] 阶段 2：沙箱（AST 白名单 + 子进程 + audit hook + 资源限制）+ 代码生成/反馈循环 + review 流程 + 多折/多 symbol 验收 + 测试；
  验收：恶意/前视/死循环样例被拦；合法策略可复现；人工 review 后才能落盘启用。

**非目标（保持）**：LLM 自动启用/自动上线；不经 review 改代码；把 test 给 LLM；"循环到 accepted 为止"；跳过沙箱。

## 9. 风险清单

| 风险 | 缓解 |
|---|---|
| 过拟合 / 多重检验（生成越多越容易"碰巧好"） | 三段切分；test 只验一次；`n_trials` 记录；walk-forward/多折；多 symbol/多 regime；最小成交数；剔除头部大赢家后仍正 |
| 前视 / 数据泄漏 | ctx 有界 + 沙箱禁 IO/import + AST 白名单；人工读代码；历史证据 train-only |
| 代码执行安全 | 子进程隔离 + AST 白名单 + audit hook + 资源限制；不在 server/live 进程执行；默认禁用 + 人工 review |
| 生成物不可解释 / 硬编码 | 阶段 1 模板优先（可读 spec）；阶段 2 代码 review checklist（无日期/价格硬编码、无未来数据、逻辑可解释） |
| 样本不足（当前 3 天） | 阶段 0 可在 1–2 周后做；阶段 1 需 2–4 周；阶段 2 需 4–8 周 + 多 symbol；报告标 `fragile` 与 `n_trials` |
| 新策略挤出旧策略 / 不成交 | 同时报"候选单独"与"加入组合"；`orders/fills` 分 regime；人工评估组合影响 |
| 成本/时间 | 阶段 0/1/2 均 1 次文本 LLM/轮 + 0 LLM 评估；ctx 只加载一次；可 Stop；`rounds` 默认小（1–3） |

## 10. 待定项（需要 owner 决定）

1. **验证切分**：是否在所有阶段引入独立 `validation` 折（推荐）；比例（70/15/15 或 60/20/20）；是否默认 walk-forward。
2. **阶段 1 模板清单**：先做哪几个策略族（vp / breakout-retest / momentum / 波动率过滤）？模板由谁写/维护？
3. **阶段 2 沙箱方案**：AST 白名单 + 子进程 + audit hook（推荐）vs 直接上 DSL；是否允许有限循环/随机（建议禁随机）。
4. **"好"的门槛**：OOS 成交数、多 symbol、去头尾/回撤门槛、`n_trials` 惩罚；是否作为 accepted 的硬门槛。
5. **落盘与启用流程**：新策略 `enabled:false` 后观察多久/是否必须 dry-run；回滚默认动作。
6. **指标口径**：`total_r` 之外哪些进报告（avg_r / median / profit factor / max DD / 连亏 / 分 regime）。
7. **UI 位置**：`Strategy Lab` 独立页 vs Evolution 第 3 tab；批准权/记录格式。

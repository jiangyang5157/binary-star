# LLM-as-Strategy 架构 + 进化 Patch 重设计（设计稿）

> 2026-12-17 · 背景：read 方向审计（LLM/rule ≈50%、24–48h 低于 base）与 VP read / XAUT VP OOS 均失败 → 用户提出「把策略本身变成 LLM」：master prompt 定义输出/共享约束 + strategy prompt 给策略思路；前面只有市场观察与蒸馏数据；LLM 直接输出 `HOLD|LONG_LIMIT|SHORT_LIMIT|LONG_MARKET|SHORT_MARKET` 或订单；不再写死规则。本文件给出架构、进化 patch 范围设计、以及当前薄 pilot。

## 1. 核心判断
- **值得作为假设验证**：当前 read→strategy→arbitrate 接口有信息损失（read 只给粗标签；策略只用 VP 价位+ATR；规则有 bug/错位）；LLM 直接看全量蒸馏数据+策略意图，可能更好地整合 VP/量价/flow/多周期。
- **但不保证方向**：已有证据显示 LLM 方向≈50%；LLM-as-strategy 必须用同一套硬标准（扣费、folds、周窗、bootstrap、OOS）评估，不能因为「集中到 LLM」就假设它会预测方向。
- **先薄 pilot，再谈架构重写**：不先大改生产；用 shadow 实验证明有增量再迁移。

## 2. 目标数据流（LLM-as-Strategy）
```
data/history ──> feature/distill（0-LLM，保留全部结构化数据/VP/regime/derived）
                    │
                    ├─ master prompt（冻结契约：输出 schema/行动语义/风险/费用/校验/JSON-only/HOLD 纪律）
                    ├─ strategy brief（短、版本化、人写；一段思路）
                    ├─ market snapshot（features + VP 结构 + regime + derived 摘要 + 最近 K 线；可选图）
                    ▼
                 LLM → {action, entry, sl, tp, confidence, reasoning}
                    ▼
               确定性 validator（价格/结构位/风险%/ATR/RR/方向/费用；不合格→HOLD）
                    ▼
                decision（记录 prompt_hash/model/feature_key/raw response/validated order）
                    ▼
                simulate / audit（fee 0.1%/边 + SL buffer + ExitPolicy + 单仓位）
                    ▼
                eval_v2 / gate（成本后 net、folds、周窗、bootstrap、门禁）
```
- **保留不变**：数据/归档/feature/profile/时间框架、fee/SL buffer/单仓位 audit、exit_policy、v2 评估/门禁、shadow 数据根隔离。
- **变化/新增**：read 阶段对 LLM 策略可不单独存在（并入策略 prompt；旧 read 保留归档）；策略=prompt+validator；decision key 加入 `prompt_hash + model + validator_version + feature_key/profile`；保存原始 LLM 响应（可 replay/audit，无需重调 LLM）；成本/token 记录；`read.mode` 增加 `llm_strategy`（或独立 stage）；多策略时每个策略独立 prompt（成本×N），仲裁用确定性规则或先单策略。
- **硬约束**：LLM 不直接决定仓位/杠杆/风险上限；validator 拒绝越界/幻觉价；exit/风险/费用由确定性层管；invalid→HOLD；0 实盘；prompt/模型版本化。

## 3. 进化 Patch 重设计（回答「prompt 越改越糊/规则越加越多」）

### 3.1 问题
- 若 patch 自由改 prompt：每轮追加规则/例外 → prompt 膨胀、噪声/冲突累积、不可归因、过拟合测试集；最终 prompt 变成不可维护的「规则汤」。
- 若完全不改 prompt：那 patch 还能改什么？需要重新定义 scope。

### 3.2 双层设计：**冻结契约 + 人写 brief + 结构化旋钮**
1. **Master prompt（冻结，不进化）**：输出 schema、action 语义、硬风险/费用/校验约束、HOLD 纪律、JSON-only、禁止编造价位。改它=框架版本升级（人工评审+bump 版本+重跑），不是 patch。
2. **Strategy brief（人写，短，版本化，不自动追加）**：每个策略一段 ≤~300 词的思路（VP 结构/趋势/区间/突破/flow 等）；新想法=新策略版本/新 brief 文件，不在旧 brief 上堆规则；prompt 文本输入 hash（`prompt_hash`）。
3. **Evolvable patch scope = 结构化策略旋钮（声明式 schema，有界）**：
   - 由 strategy schema 声明的参数，渲染进 prompt/validator，例如：
     - `entry_style`: `pullback|breakout|fade|any`
     - `target_style`: `next_level|opposite_va|measured_move|any`
     - `hold_bias`: `conservative|normal|aggressive`
     - `allowed_setups`: 子集（趋势回踩/区间 fade/突破接受）
     - `risk_pct_range`、`min_rr`、`max_entry_atr`、`fee_floor` 等（数值有界）
   - **Patch 只允许改这些有界旋钮**（像现在的 numeric grid/schema whitelist），不允许 free-text append；旋钮变化=新 strategy_version；prompt brief 与 master 文本不变。
   - 这样既保留进化能力（策略偏好/风险/选场可调），又不会让 prompt 越来越糊；每个旋钮可解释、可 A/B、可回滚。
4. **Prompt 变体库（可选）**：维护少量预注册、人审的策略 brief（3–5 个），进化从「变体选择/组合」而不是「自动生成文本」；新变体需人工评审 + 预算 + OOS 才进库。
5. **若以后允许 prompt 文本变异（默认不做）**：必须同时满足：只替换命名 slot（不 append）；净长度 ≤ 上限；一轮一个假设；保存 diff/rationale/prompt_hash；A/B 需 OOS+folds+费用门禁；预算上限；人工审阅后才进 champion；失败回滚；changelog。禁止「为通过测试而加规则」。
6. **不可 patch 的东西**：master prompt、validator/schema、fee/SL buffer/审计口径、风险上限/仓位规则、数据/feature 定义（新特征需单独预注册版本）、模型/温度（变更=显式 A/B/版本，不静默）。

### 3.3 进化流程（LLM-strategy 时代）
```
候选补丁（结构化旋钮/变体选择；有界 schema + 理由）
  → 在 train/验证（shadow）重放：用已存 raw LLM 响应或按变体重调 LLM（预算）
  → 同一 v2 尺子（成本/单仓位/folds/4周窗/bootstrap/门禁）+ OOS
  → 只有通过且相对 champion 有增量才 ACCEPT；记录 prompt_hash/旋钮/预算/token
  → 失败回滚；每轮≤预算；不碰 test 调参
```
- 关键：**prompt 文本变更与旋钮/patch 解耦**；prompt 版本进 key，evolve 只能选择已批准 prompt 变体或调有界旋钮；patch 记录里保存 `prompt_hash`、`knobs`、`model`、`validator_version`、token 成本。

## 4. 当前薄 Pilot（本轮实际跑的）
- **数据**：BTC 180d `1h_4h` shadow（`/tmp/bs_1h_4h_legacy`；1089 个 4h 决策）；**every=2 → 8h 网格 ~545 个 ts**（控成本/时间；不是全部 4h）。
- **输入**：文本快照（不是图）：macro/micro VP 结构（POC/VAH/VAL/HVN/LVN）、全部指标（EMA/RSI/KDJ/BB/KC/ATR/trend/vol/CVD/squeeze）、12 regime 布尔、derived（OI/LS/funding）、最近 16 根 1h + 8 根 4h K 线、当前价、fee；prompt ≈ 9.8k chars（~3.6k tokens）。
- **Prompt**：`config/prompts/strategy_master.md`（冻结契约）+ `config/prompts/strategy_vp_structure.md`（VP 结构自适应 brief）；prompt_hash `238c27c561d0`；model deepseek-flash；temp 0.2；JSON 输出。
- **Validator**：action 枚举；HOLD 直接通过；LIMIT 方向/距离/靠近 VP 结构位（≤0.6×micro ATR）；MARKET entry=现价；risk 0.6%–8% 价格且 0.4–5×micro ATR；RR 1.2–20；价格 sanity；invalid→HOLD。
- **模拟**：fee 0.001/边 + BTC SL buffer 10；pending fill_window=4（4h）；ExitPolicy 默认（BE1/trail1/partial2R）；单仓位 accepted；forward 1h bars。
- **评估**：accepted net/gross/fee、test、folds、4 周窗、bootstrap、零基线门禁；action/reject 分布；方向准确率（4h/24h vs base）；与同数据 rule 基线（accepted 24 closed −7.10R，test −2.31，gross +2.65，fee +9.75）对比。
- **预算判断**：单次 prompt 版本、无调参循环；~545 次调用；按 smoke 观测 ~3.6k input / ~2–4k output tokens/次；总预算预计个位数美元级（实际 token 用量记录在结果里）；若 API 失败/解析失败过高则停止，不追加大预算。
- **诚实预期**：可能仍≈50%/负；也可能因直接给 action/order + VP 结构而出现不同行为（尤其 HOLD 率、入场/目标）；无论结果，先看是否过门禁 & OOS；若失败→LLM-as-strategy 也不支持，回到暂停；若成功→再做 60d/29d OOS、多策略、正式架构改造。

## 5. 需要改的代码/资产（pilot 成功后）
- `profile.read.mode` 增加 `llm_strategy`（或新 stage `strategy_llm`）；`config/strategies/<name>/{strategy.yaml,prompt.md}`（kind: llm；schema 旋钮；output schema；validator version）；`config/prompts/strategy_master.md` 冻结；prompt_hash/model/validator version 进 decision key；raw response+validated order+reasoning 落 decision；`read`/`prompt/visual` 对 LLM 策略可跳过；`patch/evolution` 改为结构化旋钮/变体选择；`query/UI` 显示 LLM 决策理由；预算/token 统计与门禁；成本/风控不变。
- 兼容：旧 `vp_trend`/`vp_range`/read/decision/audit 保留；新流程用新 decision key/独立数据根或版本。

## 6. 风险清单
- 方向预测仍可能≈50%（最大风险）；validator 可能拒绝过多/订单同质化；LLM 输出价位幻觉；token 成本/延迟；prompt 过拟合（本 pilot 只跑一次、不调 prompt）；非确定性（存 raw、temp 0.2、重放不重调）；多策略错误相关；样本量（545 决策/8h 网格）；模型/接口变动。

## 7. Pilot 结果（2026-12-17 晚，已执行）

- 结果报告：[exp-llm-strategy-pilot.md](exp-llm-strategy-pilot.md)；数据：BTC 180d `1h_4h`，every=2（8h 网格）545 个 ts；prompt `master + strategy_vp_structure`（hash `238c27c561d0`），model deepseek-flash，temp 0.2；文本快照（~9.8k chars / ~3.6k tokens in；out 平均 ~3.7k tokens）；并发 16；总耗时 ~19 分钟（687s 主轮 + 首轮）。
- 行为：541 个 decision，**0 validator 拒绝**；action：HOLD 91（17%）、SHORT_LIMIT 249、LONG_LIMIT 200、LONG_MARKET 0、SHORT_MARKET 1；**几乎不 HOLD、以远限价为主**。
- 结果（accepted 单仓位）：orders/closed **397/117**；**net −24.98R**；gross +1.44R；fee +26.42R；win 25.6%；TP 13 / SL 104 / **no_fill 279（70%）**；avg risk 1.02%；test −9.32R；3 折全负 [−6.4,−7.96,−10.62]；6 折全负；4 周窗全负；bootstrap 95% CI [−44.6,−4.9]，P(>0)=0.006；**零基线门禁 FAIL**。
- 方向：4h 46.3%（base 多数 50.4%）、24h 47.9%（base 50.2%）→ 仍低于 base。
- 对比同数据 rule 基线（accepted 24 closed −7.10R，test −2.31）：LLM-as-strategy 更差（交易更多、no_fill 70%、费用 26.4R）。
- 成本：token in 1,947,251 / out 1,994,853（约 3.9M tokens；按 flash 单价约个位数美元级，实际以账单为准）；一次 prompt 版本，未调 prompt。
- **结论**：在本数据/prompt/validator 下 **LLM-as-strategy 不成立**（方向低于 base、HOLD 纪律不足、远限价 no_fill 70%、费用压倒、全折/周窗负）。**不据此改架构、不扩大多策略/多 prompt 预算、不实盘**；结合之前 read/rule/VP 失败 → 回到「接受方向不可预测、暂停方向交易」。若未来重启，必须先有新假设（如强制 HOLD 纪律/action-only/更结构化 VP），且预注册 + OOS + 预算上限；当前不继续调 prompt。
- 进化 patch 设计（§3）仍可作为未来 LLM-strategy 的规范：master 冻结、brief 人写短版本化、patch 仅改结构化旋钮/选变体、禁止 free-text append；但在 pilot 失败后暂不实现。

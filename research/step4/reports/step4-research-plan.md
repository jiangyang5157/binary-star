# Step4 策略研究计划（2026-12-19；Step1/2/3 冻结；0 LLM 默认）

> Owner 决定：Step1–3 冻结；从 `vp_regime` 开始，在新根 `data/` 上做 0-LLM 策略研究；之后按判断开 1–2 个简单新策略；**移动止损暂不做（留作未来福利）**；固定入场/固定 SL/TP；LLM 默认 0（若关键需先征得允许）。

## 数据 / 切分（预注册）

- 数据：`data/`，15m_1h，BTCUSDT + XAUTUSDT，ts `2026-06-20 00:00 → 2026-12-18 14:00 UTC`（17,434 obs）；只读；不改 Step1/2/3。
- **Dev（探索/调参）**：ts < **1792108800000**（2026-10-16 00:00 UTC）→ 约 118d。
- **Validation（OOS）**：ts ≥ 1792108800000 → 约 64d。
- 两个 symbol 都跑；始终分 symbol 报告；**不允许只报一个 symbol 的改善**。
- `taker/top LS` 仅近 29.4d 可用 → 不能作为全期依赖，只能做近期 ablation。
- 该 split 在跑 baseline 前固定；validation 不用于日常调参；只有预注册候选才看/报 validation。

## 统一模拟口径（暂固定）

- 固定 SL/TP（**无 trailing/partial**；移动止损留作未来）；fee=2×taker_fee_rate；sl_slippage_buffer 按 symbol 绝对价；同 bar 同时触及按保守 SL-first；单 symbol 一次最多 1 个 pending/open。
- `vp_regime` 当前：limit entry + pending timeout；新策略可使用 market 或 limit（market 模拟扩展需单独实现并记录）。
- R = (gross − fee) / (|entry−sl| + sl_slippage_buffer)；指标：net R 为主、gross R、win、avg R、maxDD、TP/SL、timeout、busy skip、enter signals、样本数。
- 不把 read/LLM 带入（`read_mode=none`）；Step3 v1.2 只作非方向 context，**不参与**。

## 停止 / 选择规则（预注册）

- 每个策略方向：第一轮最多 **3–5 个预注册结构变体**；第二轮只在有明确诊断时最多 **3–5 个变体**；不是无限网格。
- 满足任一即停该方向：连续 2 个变体在 dev 无改善；或 validation 无改善/恶化；或改善只在一个 symbol/一个 fold；或参数尖峰不稳健；或没有新机制假设。
- 记录最优点：dev 表现 + 其 validation 结果；记录失败变体；不只在 validation 上挑最好格。
- “不错”的最低门槛（探索性，不是终审）：fee 后 net/gross 不显著为负、交易数 ≥ 约 50 total（每 symbol 尽量 ≥20–30）、两个 symbol 不互相矛盾、回撤可控、参数不敏感；否则写“本数据未找到 edge”。
- 每次运行写 research log（variant id / resolved config hash / split / metrics）；最终 best 才固化生产配置。
- **指标（owner 反馈后修订）**：win rate 仅是诊断；主指标 **net R / avg R（expectancy）/ payoff / PF / maxDD / worst trade / 连续亏损 / 尾部**；胜率低但 payoff 高的组可能更优（E[R] 公式）；目标画像「小输、绝不大输、接受小赢、偶尔大赢」。
- **订单/入场质量（fillability）独立评估**：enter→busy→active→filled→closed；fill_rate=filled/active；timeout_rate；signal_fill_rate=filled/enter；avg fill wait；按 branch 也报。未成交不算亏损但没有验证机会；低 fill/低样本不能凭少数 closed 下结论；低 fill 需调 order 方式/entry offset/timeout（market vs limit）。

## 阶段

- **P0**：新根 vp_regime baseline（0 LLM）→ 诊断 branch/entry/SL/TP/成本 → 决定第一轮结构变体。
- **P1**：vp_regime 结构迭代（有预算）→ 停止并记录 best。
- **P2**：新策略：`ema_trend`（仅 EMA+ATR；用现有 EMA 8/21/55/200；20/80 不在 Observation，不为此解冻 Step2）与 `squeeze_breakout`（volatility/Donchian，无 VP）；同一 risk/cost/split/模拟口径。
- **P3**：报告；LLM 预算仍 0（需要时先问）。
- **Overrides**：`research/step4/configs/*.yaml`（base + deep-merge）；runner 记录 resolved config hash；不改生产 `config/strategy_decision.yaml`；旧 legacy `overrides.py` 不复用。

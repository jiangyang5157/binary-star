# TimesFM 在系统中的角色与整合设计

> 2026-12-24。状态：**研究边界已定；没有确定性的 Policy 规则，也不自动下单**。
> 这是一份系统设计草案，不是已验证的交易规则。
> 同日后续：LLM single-run 将四个 target 的最终 horizon q10/q50/q90 作为
> context 读入；它是单独的 LLM proposal，经人工确认后才可提交 live LIMIT。
> 这不是把 forecast 变成 deterministic policy，也不改变下面的验证门槛。

## 决策摘要

1. **停止继续扩大 TimesFM 的目标/协变量搜索。** 当前问题不是“还能预测什么”，
   而是“已找到的风险预测是否有独立样本外增量”。
2. **接受当前研究级定位**：非方向性风险预测。它回答“未来 24h/72h 波动幅度或
   已实现高低幅度（realized range）有多大”，不回答价格涨跌方向。
3. **使用边界要落盘**：把 `timesfm_capability_summary.json` 作为能力/状态清单；
   未通过独立验证的 forecast 不改变订单，只能记录或研究。
4. **系统分四层**：Step1 事实、Step2 Observation 状态、Step2F Forecast 预测、
   Step4 Policy 动作。前三层不互相读写因果数据；Policy 在同一个时点上组合它们。

当前证据：

- `XAUTUSDT range_24h`（1h→24h）是唯一通过首轮+强基线+覆盖率门槛的候选：
  相对 HAR pinball -18.0%，覆盖率 78.0%；但仍只有一个 110 天评估窗口。
- `XAUTUSDT volatility_24h/72h` 损失更低，但覆盖率只有 70.3%，不能当 80% 风险区间。
- BTC 的同类结果只比 HAR 好 4.2% / 2.5%，未达 5% 门槛。
- 价格方向、taker buy share、趋势效率没有证据。
- **没有经过验证的 15m 波动率/区间模型**；已验证的非价格目标都是 1h 输入。
- 为直接做 TP/SL，后补测试了 `up_excursion24/72`、`down_excursion24/72` 目标：
  pinball 大多不如 unconditional 或 HAR，且下尾覆盖不足；不能用于上下边界。

术语：这里的 `range_24h` **不是终端价格的 q10–q90 区间**，而是未来24h
`ln(max(high) / min(low))`。它没有符号，不说明高点向上还是低点向下，也不说明收盘价落在哪里。
终端价格路径/涨跌方向是另一个 `log_close` 目标，目前的证据不支持它。

## 层与责任

| 层 | 回答什么 | 产物 | 约束 |
|---|---|---|---|
| Step1 | 发生了什么 | 规范化 OHLCV、funding、OI、LSR 等原始/派生序列 | 唯一事实来源；时点正确；不解释 |
| Step2 Observation（蒸馏） | 当前是什么状态 | 结构、levels、regime、positioning、quality、估算清算簇 | 只看当前已知；供应状态描述，不产生交易动作 |
| Step2F TimesFM | 未来可能有多大 | 指定 horizon 的 q10…q90 分布 | 不预测方向；不读 Step2；保留 input/model hash |
| Step4 Policy | 现在做什么 | 候选方向、入场、结构 SL/TP、风险门 | 确定性；可读 Observation 与 Forecast，但必须按同一 `as_of` 对齐 |

关键约束：**不要把 Step2 Observation 与 TimesFM 输出在一个模型输入里“拼接后自动决策”。**
当前 TimesFM 是无协变量模型，且 `Observation` 的复杂状态并没有经过能提升其预测的证据。
先用 Policy 显式组合；任何协变量回灌都是新的、需要单独验证的模型假设。

## 运行时形状

```text
Step1 canonical data
   ├─→ Step2 Observation (state / regime / risk context)
   └─→ Step2F Forecast (q10..q90 for a target/horizon)
                         ↓
Step4 candidate (existing deterministic strategy)
                         ↓
   DecisionContext(symbol, as_of, candidate, state, forecast_view, portfolio)
                         ↓
               deterministic Policy / Risk Overlay
                         ↓
                  OrderIntent → Execution
                         ↓
             outcome audit + forecast calibration
```

`DecisionContext` 是未来 Policy 的单一输入视图。它必须是**只读**组合，不产生新模型；
预测层和观测层各自拥有独立 artifact/key，不互相覆盖。

### ForecastView（Policy 消费的最小形状）

```text
symbol, as_of, spec_id, model_profile, horizon_hours
target: realized_range or realized_volatility
quantiles: p10..p90 (log unit)
available: bool
quality_status: screened_candidate / research_only / validated
source keys: observation_key, forecast_key, input_hash
```

约束：

- 所有东西按 `symbol + as_of + horizon` 对齐；没有当时已有的 forecast 就不使用；
- `available=false` 时策略退回原行为，不凭空造预测；
- 不在 Policy 内重新定义“置信度”：使用原始分位数或固定、预先登记的风险映射；
- 永远把 forecast 当分布，不把它压缩成一个“看涨/看跌”评分；
- 不能把 `range` 当成最大不利偏移（MAE）；range 是最高-最低的幅度，
  不等于止损会遇到的最差回撤。用 range 做止损需要单独验证。

## 可以探索的应用（先影子、后生效）

### 使用等级

- **现在允许（研究/影子）**：BTC 和 XAUT 的所有 1h 风险预测都可用于记录、
  校准、反事实比较；不按“必须已经过门槛”限制研究。
- **候选弱使用**：如果要把波动预测先当相对风险信号，可以用它**只降风险、不放大**，
  但不能再把 q10–q90 称为真正的 80% 区间（XAUT vol 的实际覆盖只约70.3%）。
  这是明确的实验性使用，需与已验证用途分开记账。
- **暂不允许作为生效规则**：未经独立样本验证就据此修改 live 仓位、方向或止损；
  或把 `range` 当方向信号。

按风险从低到高：

### 1. 影子校准（最优先）

每个策略候选都记录当时的 forecast q10..q90、任何 baseline（EWMA/HAR）、以及实际未来值。
不改入场、不改仓位。等独立时段积累后评估：

- 覆盖率、pinball 是否仍优于强基线；
- 误差是否随波动 regime/方向偏移；
- 哪些策略/时段真的会用到这个风险信息。

这是“冻结当前候选/设定”后的确认实验，不是继续挑参数。

### 2. 风险节流（volatility throttle）

高预测波动时只允许更小的风险，条件是全部门槛通过。候选形式：

```text
raw_risk = base_risk_pct
risk_multiplier = min(1, target_scale / forecast_vol_p50)   # 仅降低风险，不放大
effective_risk = raw_risk * risk_multiplier
```

这个公式只是工作假设；`target_scale` 和是否只看波动分布上尾都必须预先定义。
没有独立验证前不得开启。不要因为低波动就自动加杠杆/加仓位。

### 3. 极端区间过滤

当 `q90` 区间超过预先定义的历史风险上界时，暂停新入场或把风险降到更低。
必须与普通最大持仓/已有风险门分开记账；不能事后根据回测换阈值。

### 4. 止损/目标宽度辅助

range/vol 是宽度信息，不是方向信息。**不能直接把预计 range 当止损距离**；
它有 high-low 对称上界，不等于最大不利偏移。若未来做宽度辅助，应先定义
一个明确的目标（例如“减少被正常波动打掉的结构止损”），再比较净 R、胜率、换手。

### 5. 跨品种分配

如果 BTC 和 XAUT 的模型都持久通过独立验证，可以用预测风险做两品种的仓位上限/风险预算。
当前只有 XAUT `range_24h` 一个研究候选，**不够**做跨品种风险平价或 allocator。

### 6. 策略选择器

用预测波动决定哪一个现有策略适用。这会增加自由度和过拟合风险，优先级最低；
在风险节流都无法证明净收益前不做。

## 验证与上线闸门

0. **现在**：研究完成边界，未接 Policy/live；已有 live 策略保持不变。
1. **Shadow**：记录 forecast + 真实结果；不改订单。需要独立时段，不能用同一 110 天调权。
2. **离线反事实**：每一策略独立比较基线 vs 单一风险机制；先登记假设和指标。
   至少看：净收益/期望 R 差、最大回撤、尾部亏损、换手、暴露、拒单率。
   只在预测质量+经济结果都有改善时继续。
3. **Paper Live**：同一代码路径、不真实下单。
4. **小规模 Live**：明确风险 cap、可回滚、逐笔审计。

门槛不应只看 pinball/覆盖率；至少同时要求：

- 独立时段仍然超过最强简单基线；
- 区间校准接近 80%，不是靠放宽到无意义宽区间；
- 策略净收益/回撤/尾部风险至少不劣，且明确知道为什么改善；
- 没有某一策略或单月贡献全部收益。

## 现在不要做

- 不把 TimesFM 当涨跌方向信号、入场评分或 LLM prompt 的“信心”；
- 不把 forecast 写进 Step2 Observation，或把 Observation 偷偷喂回当前无协变量模型；
- 不用 15m 的未经测试 forecast 版本假装有 15m 模型；
- 不因为当前候选通过了首轮就自动改 live 的仓位参数；
- 不在同一 110 天样本上继续调阈值直到“通过”；有新的独立数据再说。

## 建议的下一件具体工程任务

如果开始构建新系统，先做**只读的 ForecastDecisionLinker + 校准记录**：
为每个（symbol, as_of）的策略候选关联当时的 q10–q90、强基线、实际 realized
vol/range，记录成一个可查询的历史表。这个影子层不改变执行；等确认后再决定
是否加一个小的 volatility throttle。当前这一轮到此为止，不启动新策略。

## 已实现的只读 ForecastView / Tool 与按需刷新（2026-12-24）

- `/tools` 的 **TimesFM risk forecast** 是只读查看器；API 为
  `GET /api/tools/forecast?symbol=...`。
- 它读取最新已保存的 `ForecastInputSnapshot → Forecast` pair，不重新计算、不写新
  artifact，不读/写 Policy 或 OrderIntent。展示四个风险目标
- （range24、vol24、vol72、range72）的 q10/q50/q90、研究 verdict、历史覆盖率和
  强基线对比。
- 页面用“当前市场背景”而不是内部 Step 编号：最新 Observation 只作为独立的 `context`
  展示（价格、ATR、support/resistance、prior-day VAH/VAL/POC、liquidation_estimates），
  有自己的 `as_of`；不反向进入 forecast。
- 如果最新 snapshot 还没有 forecast，或 forecast 落后最新 1h bar，页面会明确标成
  不可用/不是最新，不能把旧预测当当前信号。
- 按需生成：Tool 的“拉取最新行情并预测”调用
  `POST /api/tools/forecast/refresh?symbol=...`（默认 `fetch=true`）→ async subprocess
  `python -m src.stages.forecast refresh --symbol ... --fetch`（一个 model backend、四个 spec）。
  它先调用现有 Step1 `ensure_history` 增量补 1h/15m klines + derived，再用最新已收盘
  15m 重建 Observation 作为市场背景，选择最新已收盘 1h bar，按现有
  `ForecastInputSnapshot → Forecast` 路径构建；同一内容 key 已存在则 reuse。
  Forecast 输入仍不读 Observation；Observation 仅用于展示背景。
- 若当前 wall-clock 已落后于本地最新 1h bar，按钮会先补行情；若已有最新 bar，则跳过
  数据拉取，直接读取/生成 forecast（已是 `already_latest` 时直接返回）。
  页面显示 `market_data_age_hours`；数据拉取失败时保留旧缓存并明确提示。
- Dashboard 的 Python 环境不需要装 TimesFM；使用 `FORECAST_PYTHON` 或
  `.venv-forecast/bin/python`。该环境还需项目基础依赖（`pip install -e .`）。
- 若没有 ML runtime，API 返回 503，并提示设置 `FORECAST_PYTHON` 或建立 `.venv-forecast`。

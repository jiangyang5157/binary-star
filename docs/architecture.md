# BinaryStar 架构 — 工作文档

> 本文档是可被任何 LLM pickup 的**工作蓝图 + 进度记录**。它描述"要做什么、接口长什么样、目录怎么摆、分几步走"。
> **当前状态（2026-12-15）**：数据架构 v3 已落地（§12）；旧 `data/prod` 布局 / `src/backtest/*` / `runs/` / `reads/` 已移除。
> 现行数据布局、key 公式、SOP 见 [`data-sop.md`](data-sop.md) 与 [`../mock/README.md`](../mock/README.md)；本文档 §1–§11 为历史设计与工作日志。

---

## 1. 为什么改（痛点）

现状：`MarketObserver`、`classifier.md`、`geometry_builder.py`、`veto_chain.py`、`strategy_config.yaml` **高度绑定在同一套 VP 逻辑**（pullback / dle_mean_reversion / hit_and_run）上。

后果：
- 想加第二种玩法（纯均线 / 动量 / 其它）就得**动公共底座、改 LLM prompt、改共用配置**；
- 历史复盘和进化**无法按策略隔离**；
- 主流程和策略耦合，风险无法小范围收敛，迭代慢。

## 2. 目标架构（6 步解耦）

```
[数据] → [蒸馏] → [LLM 读盘]      ← ①③ 策略无关，算一次，所有策略共享
                       ↓
           [策略A] [策略B] [策略C]  ← ④ 热插拔，各自逻辑+配置+校验 → 各产 1 个 Action
                       ↓
           [执行选择器] → 选最优    ← ⑤ 本地仲裁
                       ↓
           [订单管理]              ← 复用成熟底座
                       ↓
           [audit 归因策略] → [按策略进化]  ← ⑥（后续）
```

### Step 1：市场数据采集与资产生成（策略无关）

- 输入自定义标的（先只支持 Binance USDT 交易对：`XAUT` / `BTC`）。
- 双周期：**1h 宏观 + 15m 微观**（沿用当前，对应现有策略；4h 暂不引入）。
- 数据源：Binance Market API。
- 产出：标准化转换后的 K 线数据 + 衍生数据（OI / 资金费率 / 多空比 / 清算），并**合理落盘**作为公共原始底座。
- 边界：**不加载任何策略**。

### Step 2：通用数据蒸馏 / 特征工程（策略无关）

- 纯 Python，把 Step 1 数据蒸馏成一份**全面、充足**的通用特征包：
  - 结构：VP / POC / VAH / VAL / HVN / LVN 等；
  - 市场状态布尔值（Regime booleans）；
  - 常用指标：EMA、KDJ、RSI、ATR、BB/KC 等；
  - 量能与资金流衍生：Volume、CVD、OI、Funding、Liquidation、Taker ratio 等。
- 目的：把高价值特征"备足"，后续策略插件直接取用，无需改上游。
- 边界：**不加载任何策略**。

### Step 2.5：快照渲染（策略无关 = 市场信息的可视化）

- 蒸馏数据 (`FeaturePack.structure`) 里**已经含 VP 值**（POC/VAH/VAL/HVN/LVN），snapshot 直接用这些值 + M1 K 线渲染，**不重算 VP**；
- 它是"市场信息"的可视化呈现（给 LLM 看），不是新增数据依赖；
- 复用现有高价值逻辑：`ChartGenerator` + `visual.yaml`（owner 在绘图上投入大量 style/计算，直接拿）。

### Step 3：通用宏微观 LLM 观测与分析（策略无关）

- 基于 Step 2.5 图像/快照 + Step 2 蒸馏数据，**只做 1 次 LLM 调用**。
- LLM 不知道下游有哪些策略，只输出 3 类通用结论（见 §5 的 schema）：
  1. **宏观**：大方向（涨/跌/震荡/蓄势/混沌…）；
  2. **微观 + 建议动作**：小方向 + 明确操作意图（观望 / 做多 / 做空 / 追多 / 追空）；
  3. **详细理由**：给人看的完整盘面解读。
- 边界：**不加载任何策略**。

### 版本与归因（Step 6 的基础）

- **策略身份 = `(strategy_id, strategy_version)`**，`strategy_version = sha256(strategy.py + config.yaml)[:12]` —— 代码/配置一变，hash 自动变（不靠人肉 version 号）；
- **`system_version = sha256(distill.yaml + market_read.md + base.py)[:12]`** —— 区分"共享底座变了"还是"某个策略变了"；
- 每次运行 `runs/<run_id>/decision.json` 记录 `system_version` + 每条 action 的 `strategy_version`；
- Step 6 进化按 `(strategy_id, strategy_version)` 归因，只分析同一 lineage。

### 策略矩阵（当前）

| macro \ 策略 | `vp_trend` | `vp_range` |
|---|---|---|
| `TREND_UP` / `TREND_DOWN` | ✅ 回调做多/做空 | ❌ |
| `RANGE` | ❌ | ✅ VAL 做多 / VAH 做空（限价反向） |
| `COILING` | ❌（等突破） | ❌ |
| `CHAOS` | ❌ | ❌ |

> 两个策略按 regime 互斥，单 context 最多一个出单——M5 仲裁当前多为透传；等未来加入有交集的策略（如 breakout 覆盖 COILING、或第二个趋势策略）时，仲裁的"方向过滤 + RR 择优"才真正承担竞争。

### Step 4：热插拔策略（1..N 个独立插件）

- 动态加载 1 个或多个启用策略。
- 每个策略 = **专属 Python 逻辑 + 专属配置**。
- 策略输入：Step 3 读盘 + Step 2 特征包 + Step 1 基础数据。
- **注意命名区分**：`FeaturePack.structure` 里的 "VP 结构（POC/VAH/VAL/HVN/LVN）" 是 **市场特征**（Step 2）；而 "VP 策略" 是 **Step 4 的一个插件**，消费市场信息、可能只取部分特征或额外计算，最终产出订单。两者不是同一个东西。
- 策略内部走 `switch/when` 分支，独立计算 `entry/TP/SL/RR`，并运行**自己的风控/校验**。
- 输出契约：**1 策略 → 1 个 Action**（完整订单方案 或 `HOLD`）。N 策略 → N 个 Action。
- 首个里程碑：先落地 **1 个 VP 结构策略** 验证闭环。

### Step 5：本地仲裁与执行

> **C 变更（2026-12-14）**：仲裁不再用 `read.micro` 做全局方向过滤——**方向由各策略的
> Action 自带**（策略内部用 `read.macro` 自做域门控与自校验）。规则变为：丢 HOLD →
> 按 RR 降序取第一。`micro` 降级为策略可选输入（趋势策略当入场触发，震荡策略可忽略）。

- 收集 Step 4 的 N 个 Action → 过滤 `HOLD` → 丢弃与 Step 3 方向相反的 → **按 RR 降序取 1 个** → 送入订单执行/保护流（仓位、OTOCO、Guardian、Exit Ladder）。

### Step 6（后续）：按策略隔离的 Audit 与 Evolution

- 每次决策与 audit 报告**标明产出策略身份**（strategy_id + 版本 + 各策略各自判定）。
- 进化只针对同一种/同一组策略的审计结果，定向改该策略自己的配置/逻辑。
- 风险隔离、反馈快、迭代精准。

---

## 3. 已拍板的决策（来自 owner 确认）

| 议题 | 决定 |
|---|---|
| 周期 | **1h + 15m**（不是 4h+15m） |
| 标的 | USDT 交易对（XAUT / BTC） |
| 数据源 | Binance Market API |
| LLM 模式 | **文本摘要 + 多模态发图都保留**：模型支持就给图，同时给文本 |
| 做多/做空 vs 追多/追空 | 做多/做空 = **等回调挂限价（passive/limit）**；追多/追空 = **市价（market/aggressive）** |
| Step 4 热加载 | CLI = 参数输入（启用哪些策略）；未来 UI = checkbox。作为**必给项** |
| Step 4 校验 | 每个策略**必须自己通过全部合理性校验**，才产出可执行 Action |
| Step 5 选择 | 方向对齐 Step 3 → 丢弃 HOLD/反向 → **RR 降序取第一**（先简单，后续可换复合分） |
| 多策略方向 | 与 Step 3 同向 → 进候选池竞争；反向 → 丢弃（Step 3 定调，正常不会多空打架） |
| Sniper | **保留**，但**完全重写**；轻量 gate 决定"这一跳要不要花 LLM"，可从宽松开始。**优先级低** |
| 订单执行 | `order_executor`（OTOCO/Guardian/Exit Ladder/应急平仓）**高价值，直接复用**，只换上游输入适配器；参数后续再定 |
| 旧模块 | Dashboard / Evolver / Audit 允许暂时失效，等新主干走通再逐个适配 |
| 推进顺序 | 先做 **happy flow：数据 → 蒸馏 → LLM 读盘 → 多策略 → 仲裁**；sniper/audit/dashboard/进化都靠后 |

---

## 4. 目录 / 文件设计（建议）

### 4.1 config（三层边界一目了然）

```
config/
├── system.yaml                # 系统底座（策略无关）：数据源、周期、LLM provider/model/mode、默认 symbol
├── distill.yaml               # 蒸馏清单（策略无关）：要算哪些指标/布尔/结构
├── execution.yaml             # Step 5 仲裁 + 订单管理参数（先占位，后定）
├── prompts/
│   ├── market_read.md         # Step 3 LLM 读盘（策略无关）
│   └── system.md              # （可选）共享 system 指令
└── strategies/
    └── <name>/
        └── config.yaml        # 该策略专属配置（只影响该策略）
```

### 4.1.1 配置分层（目标）

```
config/
├── system.yaml               # 系统底座：数据源/周期/网络/LLM/quote（新链路自持）
├── distill.yaml              # 特征工程清单
├── execution.yaml            # M7：交易/风控/guardian（从 global_config 迁来）
├── evolution.yaml            # M7：sandbox/进化（从 global_config 迁来）
├── prompts/market_read.md    # Step 3 读盘 prompt
└── strategies/<name>/config.yaml   # 每策略专属
# M7 再拆 config/symbols/<SYMBOL>.yaml；现在沿用 symbol_config.yaml
```

`global_config.yaml` 现状：**新链路已不读它的网络/quote**（已迁入 system.yaml）；
它暂时仍被旧链路与将要复用的 `order_executor` 读取，M7 退役旧链路时拆分并删除。

### 4.2 代码

```
src/
├── pipeline/                  # 步骤 1/2/3/5（策略无关）
│   ├── data.py                # Step1：采集 + 转换 + 快照 + 落盘
│   ├── distill.py             # Step2：特征工程
│   ├── read.py                # Step3：LLM 读盘
│   └── arbitrate.py           # Step5：仲裁选择
├── strategies/                # 策略插件（热插拔单元）
│   ├── base.py                # Strategy 协议 + Action/MarketContext 类型 + 加载器
│   └── <name>/
│       └── strategy.py        # 该策略代码
├── execution/                 # 复用 order_executor（Step5b）
└── (旧的 sniper / agent / analyzer 逐步退役或迁移)
```

### 4.3 数据落盘（生产结构）—— ⚠️ 历史（已被 §12 的 v3 数据架构取代，2026-12-15）

> **目录规划（2026-12-14 定）**：
> - **durable（必须保护）**：`history/`、`reads/`、`runs/` → 迁到仓库根 `var/prod/`（独立 gitignore，删 `data/` 不影响）；
> - **ephemeral（可重建）**：`cache/`、`backtest/cache/features/`、`backtest/analysis/` → 留在 `data/`。
> - 已备份 `data/prod` → `backups/`；迁移在 LLM 全量任务跑完后执行。

```
data/<root>/<SYMBOL>/
├── cache/                           # 最新一份（覆盖写，供下一次 run 快速读取）
│   ├── klines/{1h,15m}.json
│   ├── derived/{open_interest,funding_rate,long_short_ratio,liquidations}.json
│   ├── distill/features.json
│   └── meta.json
└── runs/                            # 每次运行归档（append-only，审计/进化/回放）
    └── <run_id>/                    # run_id = UTC 运行时间 YYYYMMDD_HHMMSS
        ├── features.json            # 本次策略输入（确定性回放）
        ├── decision.json            # read + 各策略 action/reason + chosen + strategy_id
        └── snapshots/<SYM>_<tf>_<run_id>.png
```

- 快照/决策文件名统一用 **run_id**（不是 K 线时间），保证同一根 K 线内的多次运行不撞名；
- `data.runs_keep` 控制 `runs/` 保留最近 N 次（默认 500），超出自动清理。

---

## 5. 接口契约（先冻结，再动工）

### 5.0 单位约定

所有**价格 / ATR / PnL / risk / 手续费**均以**报价货币（`system.yaml → data.quote_currency`，当前 `USDT`）**计，
统一写 `USDT`，不写 `USD`（USDT 锚定美元，但本系统无汇率换算）。

### 5.1 Step 3 LLM 输出 schema（有限枚举，策略可稳定 switch/when）

```json
{
  "macro": {
    "regime": "TREND_UP | TREND_DOWN | RANGE | COILING | CHAOS",
    "bias": "BULLISH | BEARISH | NEUTRAL"
  },
  "micro": {
    "action": "HOLD | LONG_LIMIT | SHORT_LIMIT | LONG_MARKET | SHORT_MARKET"
  },
  "reasoning": "完整可读的盘面解读（给人看，自由文本）"
}
```

动作语义：

| action | 含义 |
|---|---|
| `HOLD` | 观望 |
| `LONG_LIMIT` / `SHORT_LIMIT` | 做多 / 做空（等回调、挂限价，passive） |
| `LONG_MARKET` / `SHORT_MARKET` | 追多 / 追空（市价，aggressive） |

### 5.2 MarketContext（策略输入）

```python
class MarketContext:
    symbol: str
    # Step1 基础数据（双周期 K 线 + 快照路径）
    raw: RawMarketData
    # Step2 蒸馏特征包（结构/布尔/指标/量能）
    features: FeaturePack
    # Step3 LLM 读盘
    read: MarketRead          # {macro, micro, reasoning}
```

### 5.3 Action（策略输出）

```python
class Action:
    strategy_id: str          # 策略身份（audit 归因用）
    direction: "LONG" | "SHORT" | None   # None = HOLD
    order: OrderPlan | None   # {entry, tp, sl, rr, kind: limit|market}
    meta: dict                # 附加信息（理由、指标快照等）
```

### 5.4 Strategy 协议（热插拔契约）

```python
class Strategy(Protocol):
    id: str
    def evaluate(self, ctx: MarketContext) -> Action: ...
    # 策略内部必须完成自己的校验；校验不过返回 HOLD（或带 rejected 标记的 Action）
```

加载器：CLI 参数 `--strategies vp_trend[,<name>...]`（必给），按目录/注册表发现并加载；未知策略报错退出。

---

## 6. 里程碑执行计划（一小步一小步）

> 每步完成都要：单元测试 + 一个小 demo 跑通，再进下一步。允许旧链路暂时失效。

| 里程碑 | 内容 | 验收标准 |
|---|---|---|
| **M0** | 冻结本文档的接口契约（§5）与目录（§4） | owner 确认 |
| **M1** | Step1：`pipeline/data.py` + `config/system.yaml` | 给定 XAUT，拉 1h+15m K 线，产出标准化数据 + 快照 PNG + 文本快照，落盘到 `data/<root>/XAUTUSDT/` |
| **M2** | Step2：`pipeline/distill.py` + `config/distill.yaml` | 从 M1 数据算出 FeaturePack（结构+布尔+EMA/KDJ/RSI/ATR/BB/KC+量能/资金流），落盘 distill json |
| **M3** | Step3：`pipeline/read.py` + `config/prompts/market_read.md` | 1 次 LLM，产出符合 §5.1 schema 的 MarketRead（文本模式 + 多模态模式） |
| **M4** | Step4：`strategies/base.py` + 加载器 + 首个 `vp_trend` 策略（`config/strategies/vp_trend/config.yaml` + `strategy.py`） | 给定 MarketContext，产出 1 个 Action（订单或 HOLD），含自校验 |
| **M5** | Step5：`pipeline/arbitrate.py` + `config/execution.yaml` | N 个 Action → 方向过滤 → 丢弃 HOLD → RR 降序选最优 |
| **M6** | 接执行层：复用 `order_executor`，写输入适配器 | 最优 Action → 仓位/OTOCO/Guardian 跑通（先 paper/observe） |
| **M7+** | 回归接线：sniper 重写（低优先）→ audit 归因 strategy_id → Step6 进化 → dashboard 适配 | 逐个按需 |

---

## 7. 执行层适配（M6b）

- 新的 `Action(OrderPlan)` 不复用旧的 session/geometry 结构，而是映射到现有
  `MarginOrderExecutor.sync_with_opinion(symbol, direction, entry, tp, sl)`；
- `preview_execution()` 只做映射/校验/预估数量（dry-run，不碰交易所）；
- `submit(dry_run=False)` 才真正下单；`run --execute` 会把预览写进 decision.json 的 `execution` 字段；
- 后续要支持 `market`（市价）与真正的 OTOCO/Guardian 全链路，再按需扩展。

## 8. 优先级与边界

- **现在只做 M1→M5（happy flow）+ M6 的输入适配**；M7 全部靠后。
- 旧 `sniper/trigger.py`、旧 `orchestrator`、旧 `geometry_builder/veto_chain` 在 M1–M5 期间**不删也不改**，新代码并行落地；等新主干能跑通一次 XAUT 决策闭环，再讨论退役/迁移。

---

## 8.5 已知校准问题（backtest 发现）

**regime 趋势阈值贴近噪声底**：`distill.yaml` 的 `IS_TREND` = `|efficiency_ratio(20)| ≥ 0.2`，
而随机游走 n=20 的 E[ER] ≈ 1/√20 ≈ **0.224** —— 阈值在噪声底附近。
实测 495 个 XAUT 决策点：`IS_TREND` 触发 47.7%、`IS_TREND_STRONG` 17.0%、p50|ER|=0.184。
后果：stub read 大量给出 TREND_UP/DOWN（`stub_read` 只是照布尔给结论），
把噪声当趋势；LLM 因综合结构/EMA/RSI/CVD 而更保守。
**待办**：重新校准 `trend_intensity_threshold`（~0.35-0.4）与 `trend_intensity_strong`（~0.55），
或加大 `trend_lookback`；改 `distill.yaml` 会失效特征缓存（8s 重建，可接受）。

## 8.6 全量 LLM 读盘分析计划（执行中）

目标：用 495 个决策点的真实 LLM 读盘回答下列问题，并沉淀可复用 dataset。

| # | 问题 | 方法 |
|---|---|---|
| Q1 | stub 是否瓶颈？ | 同批决策点 stub vs LLM 各回测一遍，对比 R/胜率/成交数 |
| Q2 | 分歧时谁更好？ | macro 分歧的决策点上，比较 stub/LLM 各自成交 R |
| Q3 | 按 regime 拆分 | 按 macro 分组看 R，定位哪种行情亏 |
| Q4 | LLM 是否过度保守 | LLM 读盘分布（RANGE/HOLD 占比） |
| Q5 | 沉淀 dataset | features + stub/llm read + trade 落盘，供后续策略变体零 LLM 成本回测 |

产物：`reads/<feature_hash>.json`（单点读盘）、
`backtest/analysis/<run_id>/report.json`（Q1-Q5 + 逐点 rows）。

**结果（30d XAUT，495 决策点，全量 LLM reads）**：

| | 单数 | 成交 | 胜率 | avg R | 总 R |
|---|---|---|---|---|---|
| stub | 92 | 61 | 11.5% | −0.38 | **−22.71** |
| LLM | 18 | 10 | 10.0% | −0.46 | **−4.64** |

- **Q1**：LLM 大幅减少亏损（−22.7 → −4.6），但本质是"**少交易**"（18 vs 92 单），单笔质量几乎一样（avg R 都 ~−0.4）→ 策略结构（紧止损+远目标）仍是主因。
- **Q2**：macro 一致率 70.9%；144 个分歧点上 stub 亏 **−13.47R**（LLM 显然更优）。
- **Q3**（按 stub macro）：TREND_UP **−23.07R**（主亏损来源，下跌市被误判为上涨）、TREND_DOWN **+3.37R**（唯一盈利）、RANGE −3.0R、COILING/CHAOS 0。
- **Q4**：LLM 很保守——macro RANGE 51%、COILING 21%、TREND_UP 15%、TREND_DOWN 12%；micro **HOLD 89%**。对比 stub 的 IS_TREND 触发 47.7%，说明 stub 把噪声当趋势。
- **Q5**：`data/prod/XAUTUSDT/backtest/analysis/salvaged_6a28a67495ba7e59.json`。

**复现性修复**：
- `fetch_history` 窗口改为锚定档案最后一根（不再用 `now`），同一份档案两次调用返回一致窗口（已验证 720/2880 稳定）。
- read 缓存键改为**只哈希特征内容**（排除 `distilled_at`）：删特征缓存重建后，495 个决策点的 key 完全稳定（已验证）。

**缓存已知问题**：read 缓存键含 `distilled_at`，特征重建即失效 → 建议后续改为只哈希特征内容。

## 8.7 参数扫描结果（30d XAUT，495 reads，可复现窗口）

`src/backtest/sweep.py`，网格 = `structural_buffer_atr ∈ {0.75,1.5,2.5} × target_source ∈ {macro,micro}`：

**LLM read（全正）**：
| buffer | target | fills | win | total R |
|---|---|---|---|---|
| 2.5 | macro | 7 | 85.7% | **+7.60** |
| 2.5 | micro | 7 | 71.4% | +5.21 |
| 0.75 | micro | 10 | 30.0% | +4.97 |
| 1.5 | micro | 8 | 50.0% | +4.70 |
| 1.5 | macro | 8 | 50.0% | +3.87 |
| 0.75 | macro | 10 | 30.0% | +3.48 |

**stub read（全负）**：+3.5 → 最佳也是 −9.58（2.5/macro），最差 −61.06。

**结论**：
1. **读盘质量是决定性因素**——同一策略、同一窗口，LLM read 全正、stub 全负；
2. 最佳配置 `structural_buffer_atr=2.5 + target_source=macro`（+7.60R / 7 笔 / 86% 胜率），但**样本小（7 笔）**；
3. stub 正式判定为**不可用于策略评估**（只可做冒烟）。

## 8.8 Audit + Evolution（Step 6，B1/B2）

**Audit**（`src/backtest/audit.py`）：对数据集逐个策略单独回测 + 组合仲裁回测，
按 `(strategy_id, strategy_version)` 汇总 orders/fills/win_rate/avg_r/total_r，
落盘 `data/prod/<SYMBOL>/audit/<run_id>/audit.json`（durable）。只用缓存 reads，零 LLM 成本。

**Evolution**（`src/backtest/evolve.py`）：提议配置网格 → **样本内(70%)选优** →
**样本外(30%)验证** → 采纳/拒绝；`--apply` 且被采纳才回写策略 config（行级替换、保留注释）。

**首次真实运行结论**：候选 `structural_buffer_atr=2.5` 样本内 +6.28R（6 笔），
但样本外仅 +1.32R（1 笔），输给 baseline 的 +3.24R → **判定为过拟合，拒绝采纳**。
说明之前 sweep 的 +7.60R 是 in-sample 偏差，Evolution 的 holdout 验证把它拦下了。

## 8.9 ExitPolicy（执行层退出管理）

`config/execution.yaml → exit_policy`：R 倍数触发（`breakeven_r` / `trail.start_r` /
`trail.distance_r` / `partial_tp`），纯函数 `src/execution/exit_policy.py`，
simulator 与实盘共用（实盘适配器待接 Guardian）。应用到**每一笔策略订单**。

**对比（vp_trend, LLM reads, 冻结窗口）**：
| 标的 | static | managed（默认 breakeven1.0/trail1.0） | managed（扫描最优） |
|---|---|---|---|
| XAUT | +3.48R / 30% win | −0.21R / 50% win / dd −3.28 | **+3.74R**（breakeven1.5 + trail3.0） |
| BTC | −4.62R / 26% win | **+2.37R** / 42% win / dd −4.59 | +2.37R（breakeven1.0 + trail1.0） |

**holdout 验证**（70% train / 30% test，`evolve --exit-grid`）：
| 标的 | 候选 | 样本内 | 样本外 | 结论 |
|---|---|---|---|---|
| XAUT | breakeven 1.5 + trail 3.0 | +1.88R/8笔 | **+1.86R/2笔** | ✅ 采纳 |
| BTC | breakeven 1.0 + trail 3.0 | +3.98R/13笔 | −1.66R/6笔 | ❌ 拒绝（baseline 更好） |

**最终配置**（`config/execution.yaml → exit_policy.symbols`）：XAUT 用宽 trailing
（breakeven 1.5 / trail 3.0），BTC 用默认（1.0 / 1.0）。应用后 audit：
XAUT **+3.74R / 60% win / dd −2.64**；BTC **+2.37R / 42% win / dd −4.59**。

**C1 实盘适配器**（`src/execution/guardian_adapter.py`）：把 ExitPolicy 的
`MOVE_SL / PARTIAL_CLOSE / CLOSE` 映射到 executor 操作
（`cancel_all → partial_close → place_oco` 等），假 client 单测覆盖。

**Gate（执行门控）**（`src/execution/gate.py`）：pipeline 输入是已收盘蜡烛的特征，
输出只在新蜡烛收盘时变化 → 决策按 `interval_minutes`（默认 15m）触发，零 LLM 成本；
`min_interval_minutes` 防抖。集成进 ExecutionLoop。

**C2 新执行循环**（`src/execution/loop.py`）：IDLE → PENDING → OPEN → IDLE。
决策节奏跑 pipeline、每 tick 跑 ExitPolicy；dry-run 用 NullClient + 模拟成交；
live 模式进场走 `submit()`（`sync_with_opinion`）、成交检测与持仓管理走真实
client（`get_symbol_position` / OCO / 部分平仓）。旧 daemon 已删除（回滚点：tag `pre-legacy-cleanup`）。

## 9. 待定项（defer）

**已完成**：sniper gate（`ExecutionGate`）、audit/evolution 归因 schema、执行层
（ExitPolicy/gate/loop/executor/live runner）、paper 回放验证（`tests/unit/test_live_replay.py`）、
dashboard 全页适配（旧 UI + 新 API）、`config/symbols/<SYMBOL>.yaml`、旧链路退役
、live 交易日志（`trades.jsonl` + Performance Source 筛选）。

**仍 defer**：
- 4h 周期、非 USDT 交易对、非 Binance 数据源；
- Step 5 的"最优"是否升级为复合分（RR + 其它）；
- **testnet/paper 实盘单验证**（真实成交/OCO 行为）——需要真实单；
- 回测决策详情页（从 `reads/` 展示历史决策点）——可选；
- **策略生成（Strategy Lab）**：LLM 写策略（阶段 0 自动多轮参数提议 → 阶段 1 参数化模板/DSL → 阶段 2 沙箱代码 + 人工 review）
  ——设计稿见 [`strategy-lab-design.md`](strategy-lab-design.md)；前置：样本 ≥2–4 周 × 多 symbol、三段时间切分/walk-forward。

---

## 10. 设计原则（owner 增补）

1. **复用高价值逻辑**：尤其 snapshot 图表（`ChartGenerator` + `visual.yaml`）、以及现有的指标/VP/CVD 等算法，提取有价值的，别重造。
2. **不兼容旧架构**：代码、config 全部向前看，该重命名就重命名，追求 clean / well-designed。
3. **策略插件要灵活**：独立专属实现 + 专属配置，接口该用就用（我来决断），未来会加多个策略。
4. **audit/进化（后置，但要想清楚归因）**：如何对不同策略组合 + 不同版本号之间的逻辑做处理、进化报告的 impact 如何保证"只针对相关策略组"——等上游数据/接口敲定后专门分析一次。

## 11. 工作日志

| 日期 | 里程碑 | 内容 |
|---|---|---|
| 2026-12-14 | M0 | 完成需求对齐，产出本文档 v1（接口契约 + 目录 + 里程碑）；尚未动工 |
| 2026-12-14 | M0b | owner 增补 4 条设计原则；修正 snapshot 顺序；确认复用 ChartGenerator/visual_config/指标算法 |
| 2026-12-14 | M1 | `config/system.yaml` + `src/pipeline/data.py`（collect/standardize/persist/load_raw）+ 测试 |
| 2026-12-14 | M2 | `config/distill.yaml` + `src/pipeline/indicators.py` + `distill.py`（FeaturePack：VP结构/指标/12布尔/衍生）+ 测试 |
| 2026-12-14 | M2.5 | `src/pipeline/chart.py`（FeaturePack/K线→ChartGenerator PNG + VisualContextSummarizer 文本）+ 测试 |
| 2026-12-14 | M3 | `config/prompts/market_read.md` + `src/pipeline/read.py`（1 次 LLM → `{macro,micro,reasoning}`，严格枚举 + 保守回退；文本/多模态）+ 测试 |
| 2026-12-14 | M4 | `src/strategies/base.py`（MarketContext/Action/OrderPlan/Strategy/加载器）+ 首个 `vp_trend` 策略（专属 config + 自校验）+ 测试；SnapshotBundle 拆到轻量 `models.py` |
| 2026-12-14 | M5 | `src/pipeline/arbitrate.py`（方向过滤→丢 HOLD→RR 降序取第一）+ 第二个策略 `vp_range`（RANGE 价值区反向）+ 多策略集成测试 |
| 2026-12-14 | M6a | `src/pipeline/run.py`（1→5 一条龙，`--collect` / `--no-llm` / `--json`）+ 集成测试；真实 XAUT 冒烟通过 |
| 2026-12-14 | M6a' | 生产数据布局：`cache/`（最新）+ `runs/<run_id>/{features,decision,snapshots}`（归档，run_id 命名不撞名，`runs_keep` 保留）+ 真实 XAUT 冒烟验证 |
| 2026-12-14 | M6a'' | 版本/归因：`strategy_version`（策略代码+配置 hash）+ `system_version`（共享底座 hash），decision.json 记录 |
| 2026-12-14 | M6b | `src/execution/adapter.py`（Action→`MarginOrderExecutor.sync_with_opinion` 薄适配；dry-run 只预览不下单）+ `run --execute` + 测试 |
| 2026-12-14 | B1 | `src/backtest/audit.py`：按策略/版本汇总回测结果（durable audit.json） |
| 2026-12-14 | B2 | `src/backtest/evolve.py`：提议→样本内选优→样本外验证→采纳/拒绝；真实运行拒绝了 buffer=2.5（过拟合） |
| 2026-12-14 | EXIT | `config/execution.yaml` + `src/execution/exit_policy.py`（纯函数 breakeven/trailing/partial TP）+ simulator 适配；`sweep --exit-grid` 扫描；两标的验证 ExitPolicy 净收益但参数标的相关 |
| 2026-12-14 | M6c | 配置自持：`system.yaml` 加 `network.binance`；`resolve_symbol` 支持 quote 参数；`BinanceFuturesClient` 支持 network_config —— 新链路不再读 global_config 的 network/quote |
| 2026-12-14 | BT | Backtest 骨架（simulator/stub read/runner/data + 落盘）；真实 30d XAUT：495 决策/92 单/51 成交/胜率 11.8%/总 R −54。止损扫描 0.75→2.5 ATR 改善到 −15R 后平台；micro 目标更差。结论：仅调止损不够，瓶颈在 **entry/read 质量或 TP/SL 设计**，需下一步实验 |
| 2026-12-14 | BT-data | 本地历史档案 `data/<root>/<SYMBOL>/history/<interval>.jsonl`（append + open_time 去重 + 增量 sync），回测优先读档案、只补尾部；已验证第二次运行 fetch=0 |
| 2026-12-14 | BT-cache | 决策点特征缓存 `backtest/cache/features/<key>.json`：495 点首次 8s、二次 0s；参数扫描从 20s/变体降到 ~0s/变体 |
| 2026-12-14 | BT-llm | `llm_compare.py` + 文本快照（不渲染图）：stub vs LLM 同批决策点。62 点样本：stub +12R(9 fills)、LLM +6.5R(5 fills, 60% 胜率)；LLM 明显更保守（多为 RANGE/HOLD）。**样本太小 + 与全量 495 点 (-46R) 差异大，结论不成立**，需全量或更大随机样本 |
| 2026-12-14 | BT-cal | 发现趋势阈值贴近噪声底（见 §8.5）。阈值扫描 0.2→0.4 改善 −54→−28R；2D（止损 2.5 × 阈值 0.4）最好 −14R，仍为负 → **读盘校准是因素之一，但策略结构（紧止损+远目标）才是主因，需要重设计而非只调参** |
| 2026-12-14 | Data | data/prod 重构（history/reads/backtest/audit/evolution）；reads 重生成；**冻结窗口** `reads/_window.json`（追加数据只增决策点、旧 reads 不失效）；BTC 数据集（495 reads） |
| 2026-12-14 | BT-sweep | `sweep --exit-grid`：XAUT 宽 trailing（breakeven1.5/trail3.0）最优、BTC 默认最优；`evolve --exit-grid` holdout 验证 XAUT 采纳、BTC 拒绝 |
| 2026-12-14 | EXEC | C1 `guardian_adapter.py`（ExitPolicy→executor 操作映射）+ C2 `execution/loop.py`（IDLE/PENDING/OPEN，dry-run 默认，live 接线）+ `execution/gate.py`（15m 蜡烛收盘决策，零 LLM） |
| 2026-12-14 | DOC | `docs/data-sop.md` + `docs/operations.md` + 本文件收尾 |
| 2026-12-15 | DATA | 旧 `data/prod` 数据集删除、数据架构从头设计：分层产物 `history / feature / read / decision / audit / patch`（+ live 执行、logs），live=backtest 统一为 one-off，输入寻址 key；数据根改为 **`data/`**（`system.yaml → data.root`，env `DATA_ROOT` 可覆盖）；`data/` 加入 `.gitignore` |
| 2026-12-15 | DATA-impl | v3 落地：`src/store/*`（keys/paths/manifest/history/artifacts/query/io）+ `src/stages/*`（history/feature/read/decision/audit/patch/run/simulate）CLI；`distill.yaml → window 336/240`（macro 只取已收盘 bar）、`system.yaml → grid_step`；旧 `src/backtest/*` + `pipeline/run.py` 移除；live_runner/loop 接新 stages（`live/` 路径 + `decision_key`）；dashboard/API 全部走 `store.query`；`mock/` 重建（真实 key 公式 + 闭环校验）+ `scripts/build_mock.py`；docs 重写；262 tests 全绿 |

---

## 12. 数据架构 v3（现行，2026-12-15 起）

> 旧 `data/prod` 布局（§4.3）已废弃；`src/backtest/*`、`pipeline/run.py`、`runs/`、`reads/`、`outcomes.jsonl`、`evolution/` 均移除。
> 现行布局 / 字段 / key 公式见 [`data-sop.md`](data-sop.md) 与 [`../mock/README.md`](../mock/README.md)；源码 `src/store/keys.py`。

目标：**灵活（任意 ts one-off）、优雅（每层 = 输入 key + 版本 → artifact）、成本控制（唯一贵产物 read 按输入寻址复用）、测试友好（纯函数 + mock 数据根）、可扩展（新 stage / 新配置 = 新 hash）**。

### 12.1 分层与目录

```
data/
├─ logs/app.jsonl                     # 统一日志（component = stage / live / server / job）
└─ <SYMBOL>/
   ├─ manifest.json                   # {schema, symbol, timeframes, default_grid_step, created_at}
   ├─ history/{15m,1h}.jsonl          # 1 raw klines（只存已收盘；open_time 去重，first-write-wins）
   ├─ history/derived/*.jsonl         #   raw derived（OI / 多空比 / 资金费率 / 清算）
   ├─ feature/<ts>_<key>.json         # 2 蒸馏（有界窗口 + distill_version）
   ├─ read/<ts>_<key>.json            # 3 LLM read（唯一贵产物）
   ├─ decision/<ts>_<key>.json        # 4 read + 策略组 → actions/chosen（= session）
   ├─ audit/<ts>_<key>.json           # 6 模拟结果（**只 resolved**）
   ├─ patch/<run_id>.json             # 7 进化报告（selection 引用 + 候选/采纳）
   └─ live/{loop_state.json,trades.jsonl}   # 5 运行态（唯一 mutable；真实成交引用 decision_key）
```

- **内容寻址**：`key = H(*inputs, versions)`，`H` = canonical JSON → sha256[:12]；`ts` = 决策 bar `open_time`；文件名 `<UTC ts>_<key>.json`。
- **有界窗口（无前视）**：`feature(ts)` = 决策时刻（`ts+micro` 收盘）之前最近 N 根**已收盘** bar（micro `open_time ≤ ts`；macro `open_time + macro ≤ ts + micro`）+ derived 摘要；N 在 `distill.yaml → window`（336/240）。
- **derived 进 raw store**：feature 输入全部来自 raw；ts 缺必要 derived → 不是有效决策点。
- **网格**：`ts % (step·micro) == 0`（UTC epoch 对齐）+ 窗口满 + derived 可用；无 anchor / 无 warmup。
- **audit 只 resolved**：`tp/sl/no_fill`（no_fill 需 fill_window 走完）→ 写；`hold`/`open`/`pending` 不写（按需派生）；严格 1（有 order 的）decision : 1 audit；幂等。
- **live = backtest**：live 走同一个 `run_one(symbol, ts)`（1→4）；decision 不带 `source`；真实成交在 `live/trades.jsonl`（引用 `decision_key`）；"谁/何时"在 logs（`run_id`）。
- **版本**：config canonical hash（自动）+ 显式 `*_VERSION` 常量；改策略 → 新 decision（零 LLM）；改 exit → 新 audit（零 LLM）；改 prompt/模型/窗口 → 新 read（LLM）。

### 12.2 代码地图

- `src/store/`：`keys`（H / 版本 / key 公式 / 网格对齐）、`paths`（env > cfg.data.root > data/）、`manifest`、`history`（raw 读写合并、`ensure_history`、窗口与 hash）、`artifacts`（产物读写/列举）、`query`（decision+read+audit → 行/交易/汇总/详情/live 状态）、`io`。
- `src/stages/`：`history`（1）、`feature`（2）、`read`（3；LLM + `--dry-run` 成本）、`decision`（4）、`audit`（6；resolved-only）、`patch`（7；进化）、`run`（one-off 1→4 + bulk + `decide_action` 给 live）、`simulate`（纸面模拟）、`common`（ts / 网格 / 默认策略）。
- `src/pipeline/`：`data`（Candle/RawMarketData/config）、`distill`（FeaturePack；window 校验）、`chart`（snapshot 渲染到临时目录）、`read`（LLM）、`arbitrate`。
- `src/execution/`：`live_runner`（`_decide` → `stages.run.decide_action`；写 `live/`）、`loop`（trades 带 `decision_key`）、`exit_policy` 等。
- `src/dashboard/`：API 全部走 `store.query`；页面 Live / Decisions / Decision detail / Performance / Run / Logs / Tools。
- `mock/` + `scripts/build_mock.py`：样例数据根（本地、gitignore；真实窗口 240/336 + 真实模拟；覆盖 hold/tp/sl/no_fill/open/pending；`test_dashboard_flow.py` 调 `build()` 生成到 tmp 跑真实 API）。
- 移除：`src/backtest/*`、`src/pipeline/run.py`、`pipeline/data` 的旧 cache（collect/persist/load_raw）、`runs/`、`reads/`、`_window.json`、`outcomes.jsonl`、`evolution/`。

### 12.3 与旧设计的差异（为什么重做）

| 旧问题 | v3 |
|---|---|
| live 用全量前缀、grid 用有界前缀 → 特征永远对不上 | 统一有界窗口；live == grid == one-off |
| grid 无 derived、live 有 → 特征不同 | derived 进 raw store；feature 输入全来自 raw |
| grid 的 macro 窗口含"正在形成的 1h bar"（前视） | 只含已收盘 macro bar（`open_time + 1h ≤ ts + 15m`） |
| 写入时算 key、重跑时要重新发现 | 输入寻址：先算 key 再查存在；prepend 不失效 |
| audit 聚合报告 + outcomes 1:N、未决语义绕 | 只 resolved；1:1；open/pending 派生 |
| live/backtest 混 `source`、需要窗口冻结文件 | 统一 decision；`live/` 是唯一 mutable |
| 数据簇是 `data/prod`，混杂缓存/派生/durable | `data/` 根；`read/` 唯一贵 → 备份 |
| 2026-12-15 | MOCK+UX | mock 重建（`scripts/build_mock.py`：16 个决策点覆盖 hold/tp/sl/no_fill/open/pending；真实窗口 240/336 + 真实 `simulate_order`/`exit_policy` 产出 audit；`run/plan` 在 mock 上显示全复用 0 次 LLM；README 自动生成）；Performance 的 Decision quality 重画（x=时间 · y=信心 · 气泡大小/颜色=盈亏 · 空心=未命中 TP/SL · 小点=HOLD；trades 表加 Conf 列）；Run 页重做（一次 1→4 预检/结果链路 + audit 覆盖/最近审计 + evolution selection/网格/patch 报告与历史；新增 `/api/run/plan`、`/api/patches`、audit 覆盖计数）；JS runtime 测试覆盖 scatter 与 Run 页 |
| 2026-12-15 | UX+ | 全面 UX uplift：① 修复 Logs `read` 统计（`log_summary` 仍用 `llm`；`log_event` 的 `ts` 保留字段防止被 decision ts 覆盖）+ mock live 数据从 decision/audit 派生；② Decisions 列表（结果/信心/策略列 + 服务端筛选 + 统计条 + URL 状态 + 数据集新鲜度横幅）；③ 数据集版本检查 `dataset/status`（read 记 `distill_version`）；④ Live 卡（上次决策结果 / 持仓 meta·已等·开仓决策 / 最近平仓 / loop 事件 / 下次决策时间修正）；⑤ Decision 详情（Live vs audit 对照 + Trace keys/版本/时间线 + 单点重跑 audit）；⑥ Logs（READ/AUDIT 健康卡、全组件可读描述、run_id 聚合、时间窗默认 24h/最近一次 run）；⑦ Run（结构化网格编辑器、候选表、audit 实时进度、最近决策填回 ts、from/to 范围）；⑧ Performance（By strategy、equity 时间刻度、P&L 排序、统一徽章）；⑨ Tools（Symbol 精度 + 从最新决策带入）；⑩ Shell（侧栏数据新鲜度 + loop 状态）；⑪ `audit_decision` 本地优先（能定结果就不拉网络）；`patch` 候选 fitness `-inf` → JSON null；276 tests |
| 2026-12-15 | Backtest | 回测/自进化数据集（`backtest/` 根的首次实跑 + Run 页工作流）：① 数据根同格式（manifest `default_grid_step=2` → 30m 网格；raw 16 天预热 + 1 天窗口 = 48 决策/symbol；真实 XAUT+BTC 首轮：read 48/symbol ≈ 8.5/6.6min、orders 18/13、audits 17/9、patch 双 rejected=样本不足）；② `run --progress` 逐 ts 进度 + 凭据类错误 fast-fail（`_fatal_error`，只记 1 条 error）；③ `ai_factory` 自动 `load_dotenv()`（stage CLI 也读 `.env`）；④ `/api/backtest/plan/{symbol}` 预检（0 写入/0 LLM：合法 ts、feature/read/decision 新建·复用、LLM 次数/耗时、raw 预热起点、窗口不足/缺 key/混采样率提示、订单预估）；⑤ `/api/jobs/run` 扩展 `kind=history|run` + `/api/audits/run` 支持 `--from/--to`（窗口审计）+ 首次 run 把 step 写入 manifest；⑥ Run 页「Backtest 窗口」区（预检 → 拉 raw → 计算 → 审计 → 去进化；进度/输出；数据集概览）；⑦ `dataset_status` 加 `kinds`/`history` 覆盖；⑧ `docs/backtest-sop.md`；tests 284 |
| 2026-12-15 | UX/Perf | ① 信心保持 3 档（high/medium/low，LLM read 输出）：`query.confidence_stats` 按 macro_confidence 分桶（decisions/orders/resolved/closed/wins/losses/win_rate/avg_r/total_r），`performance_from.avg_confidence` 改为真实计算（high=1.0/medium=0.5/low=0.0，按 orders），Performance 新增 **By confidence** 表；真实 backtest 首轮：high 8 决策 4 单（0 已结算）、medium 87 决策 27 单 26 结算 4 胜 28.6% −4.41R、low 1 决策 0 单 → 3 档目前几乎全 medium；② Run 页 Backtest 窗口布局重做：范围控件短标签 + 对齐、数据集概览块（bt-overview）、预检三栏统计卡（合法决策点 / LLM read / 订单预估）+ 明细行（raw / feature·decision / 该根已有）+ 错误警告区、动作条（bt-actions）与状态分隔、数据根徽章；tests 285 |
| 2026-12-15 | UX | Run 页 **Audit** / **Evolution** 区块重做：① Audit：`_audit_progress` 加 `kinds`（tp/sl/no_fill/open/hold）与 `policy_hash`（exit policy key），`audit-history` join decision 带 strategy/direction/entry/exit_price；UI = 状态行（audit 已最新/待审计 N + exit_policy hash）+ 4 统计卡（已下单/已出结果/未定/待审计）+ 最近审计表（策略/方向/Bars/查看）+ 运行进度；② Evolution：`/api/patches` 支持 `ts_from/ts_to` → selection 预览（decisions/orders/audits/closed + 70/30 split train/test 及各自已结算 + 门槛 min_fills 5 / min_fills_test 2，常量移到 `patch.py`）；UI = 范围预览块（含样本偏少提示）+ 两列网格（候选数/模拟量预估）+ 报告重排（ACCEPTED/REJECTED 徽章 + 中文结论（含“train 最优=基线”“样本外没过基线=过拟合”）+ 参数覆盖 chip + 基线 vs 候选 train/test 对比表 + 候选排名（chosen 高亮/样本不足）+ accepted 后写回与下一步提示）+ patch 历史（accepted 计数、当前报告高亮、点击切换）；`pollJob` 不再把 history/run 作业显示进 Evolution；tests 285 |
| 2026-12-15 | UX | Run 页流程按钮统一：Audit（窗口）= 直接跑窗口范围；Evolution 原先「去进化 ↓」只填范围+跳转，与 Audit 不对称 → 改为 **「▶ 运行进化（窗口）」**：填窗口 ts 到 Evolution 的 From/To，并用下方 Evolution 的当前配置（策略 / 网格 / 是否写回）直接运行（不调 LLM），运行/完成状态同步到 Backtest 状态行；Evolution 区自己的「▶ 运行 evolution」仍用其 From/To 任意范围。确认框合并为一张（范围 + 切分 + 候选数 + 是否写回）。窗口审计启动时顺带把 Audit 区 Symbol 同步为窗口 symbol（`c49bde0e`）。tests 285 |
| 2026-12-15 | Evolution | **进化 v1**（设计定稿见 `docs/evolution-design.md`）：① 两模式共用同一确定性评估器：`网格搜索`（手填网格，0 LLM）与 `--llm-propose`（1 次文本 LLM 读 train-only 证据 → `diagnosis` + 参数网格/候选 → 白名单/域/规模校验 → 本地核对；`--eval-grid` 对照手填网格；证据 = 源码/仲裁/模拟/exit 源码 + schema 域 + 当前配置（含 per-symbol exit 合并值与来源）+ train 聚合/逐笔(≤120)/HOLD(≤80)/最近 4 次 patch 摘要；test 只给计数、不给结果）；② selection 当前版本过滤（strategies/read/distill/decision_version）+ 窗口/产物检查 + 跳过计数，先过滤后 70/30 切分；`/api/patches` 预览与评估同口径（`query.selection_health` + `window_readiness` 与 `window_at` 同口径）；③ 新 schema 白名单 `config/strategies/*/schema.yaml` + `config/exit_policy_schema.yaml` + `config/prompts/evolution_advice.md`；未知 key 拒（修掉网格 typo 静默无效）；④ 报告 v2：`mode/grid_source/grid/exit_grid/selection/thresholds/fragile` + 候选 `source`（grid/llm_grid/llm_candidate）+ `chosen_source` + `proposal`（diagnosis/grid/grid_notes/rejected/model/prompt_hash/evidence_hash/advice_ref）+ 全候选（≤120）；`advice/<run_id>.json` 存原始 prompt/响应/校验；⑤ 写回 **report-first**：运行不再写回；`ACCEPTED` 报告点「应用采纳」→ `POST /api/patches/{symbol}/{run_id}/apply`（校验 accepted/未写回/当前策略版本与 exit hash 未变）→ 策略覆盖写 `config/strategies/<name>/config.yaml`（全局）+ exit 覆盖写 `config/symbols/<SYMBOL>.yaml` 的 `exit_policy`（per-symbol，行级保注释，`config/symbols` 不碰 execution 全局）via `patch_symbol_exit`；`applied` 记 old→new/文件/新 hash/scope；修掉旧 applied 不能只写 exit 的坑；mock 根拒绝写回；CLI 保留 `--apply`、`--llm-propose`、`--eval-grid`、`--min-fills`、`--min-fills-test`；⑥ 门槛 `min_fills/min_fills_test` UI 可调（默认 5/2）+ `fragile`（test fills<5 或 train fills<10）+ 样本偏少提示；⑦ UI：Evolution 两 tab + 选择集（旧版本/窗口跳过 + 去全量刷新）+ 网格编辑器/预估 + LLM 证据说明/对照勾选 + 报告（诊断/提议网格/带入网格/来源列/被拒提议/样本脆弱/应用采纳与已写回 old→new/无提议态）+ 历史（模式/状态徽章）+ Backtest 窗口按钮跟随模式；⑧ 测试：`test_patch_evolution.py`（schema/stale 过滤/evidence train-only/fake LLM/写回/apply 端点）、`test_dashboard_flow.py`（预览/job flags）、JS harness 三套（RUN/BACKTEST/EVOLUTION）；全量 302 passed；docs：evolution-design/backtest-sop/operations/data-sop |
| 2026-12-15 | UX/Ops | Run 页 Backtest 窗口：`b-stop`（停止拉 raw/计算/从窗口启动的进化；`/api/jobs/stop`；停止后状态「已停止（已完成的保留；再点继续只补缺）」+ 重新预检）；状态栏改取最新 `[i/N]` 进度行（剥日志前缀、过滤 chart 噪声，不再被 `chart_generator INFO` 截断）；刷新/重开页面若 `history/run` 仍在跑 → 自动续上进度与 Stop；evolve 停止状态不再写「完成」。**reload 安全**：`server.py` 加 `--no-reload` + `RELOAD_EXCLUDES`（排除 data/mock/backtest/tests/docs/scripts，只有源码 .py 才触发重载）；起因：跑 BTC 计算时改 `tests/*.py` 触发 uvicorn 自动重启并按掉在跑 job（20/94 已落盘，可续跑）。测试：JS 新增 `BACKTEST_STOP_HARNESS`（续跑/进度行/Stop/重新预检）+ 模板断言；flow 新增 `test_uvicorn_reload_options`；全量 304 passed |
| 2026-12-15 | Evolution | **去掉默认网格**：删除 `DEFAULT_GRID`（`src/stages/patch.py`）/`/api/patches` 的 `default_grid`；网格编辑器不再预填（初始为空，`带入网格` 才填）；校验要求**至少一个参数**：`validate_manual_grid({}, {})` → `网格为空：至少填一个策略参数或 exit 参数（不再有默认网格）`；LLM 模式不需网格但 `include_grid` 必须非空（校验在 LLM 调用前，不花 LLM）；`_job_cmd` 对 `include_grid` 总带 `--eval-grid`（空网格由 CLI 报 ERROR exit 2，不静默忽略）；UI：空网格 → 预估提示「未填网格…」、运行按钮禁用、点击提示；`pollJob` 不再覆盖 run 按钮的禁用态。测试：`test_grid_required_no_default`（函数+CLI）+ `GRID_REQUIRED_HARNESS`（不预填/空网格拦截/LLM 免网格/勾对照需网格/填后发送 grid）+ 既有 harness 改为模拟用户自填网格；docs（evolution-design/backtest-sop/operations） |
| 2026-12-15 | Evolution / Backlog | ① 设计稿 [`strategy-lab-design.md`](strategy-lab-design.md)：LLM 写策略的三阶段路线（阶段 0 自动多轮参数提议 / 阶段 1 参数化策略模板+受限 DSL / 阶段 2 自由代码 + 沙箱 + 人工 review）、数据与验证纪律（train/val/test 三段、test 只验一次、`n_trials`、最小样本、walk-forward）、沙箱安全边界、产物/API/UI 草案、风险表、待定项；② 修 `format_history`（给 LLM 的 patch 历史）**去掉 test 结果 / accepted / applied**，只给 train 表现 + 网格 + 诊断 + 被拒项（多轮/自动循环不泄漏 holdout 的前提；`format_evidence` 历史行同步；`test_llm_history_is_train_only`）；tests 307 |
| 2026-12-15 | UX | **UX 第二轮（review + 修复）**：① 「刷新已有范围」：新增 `query.existing_decision_range`；`/api/backtest/plan` 与 `/api/patches` 返回 `existing_range`；`/api/patches` 增 `strategy` 参数 + `current_config`（策略 global 参数 + doc / 该 symbol exit 生效值/覆盖/hash / `affected_symbols`）+ 每份报告 `config_match`（评估时版本 vs 当前；`applied_drift`）；apply 增 `skipped`、`affected_symbols`、`next_steps`（策略变→本 symbol 全量 + 其它 symbol 刷新已有；仅 exit→审计）并回填报告；UI：黄条「刷新已有（N 个，0 LLM）」、Backtest「填入已有范围」、当前生效配置 chips、配置已变停用 apply、已写回后被手改提示、旧版报告 banner、样本提示改为 `chosen（排名第 1 的候选）+ 基线成交`、KPI strip（test Δ / 成交 / 胜-负 / 候选数）、基线 vs 候选加胜-负行、候选来源筛选 + 显示全部 + test（仅 chosen）列 + schema doc tooltip、apply 确认框列作用域/影响 symbol/将跳过键、写回后下一步动态显示；② 全局：sticky job bar（运行/失败/停止 + Stop）、`conn-banner`（断连/重启自动重试 + 恢复 onConn 重载）、Logs 失败 3s 重试 + 上次成功时间 + 立即重试、时区统一（显示 NZ；输入 UTC ISO）、侧栏「时区 NZ」；③ a11y/设计系统：tokens `--text-muted #7f90a8` / `--bear #e96a5e`（对比度 AA）、skip link + `<main id>`、`aria-current`、`aria-live` 状态、tabs `role=tablist/tab + aria-selected`、表单 `<label for>`（run/logs）、emoji 图标→inline SVG（run/logs）、导航重排 Live/Run/Decisions/Performance/Tools/Logs；④ tests：`APP_CONN_HARNESS`、`CONFIG_GATE_HARNESS`、EVOLUTION/RUN harness 更新、flow tests（existing_range/current_config/config_match/apply next_steps/skipped）、strategy/apply 测试改为读取当前配置（不再硬编码被 apply 改掉的值）；tests 309 |
| 2026-12-15 | UX | **UX 收尾**：① Performance `Decision quality`：**HOLD（未下单）默认隐藏**（原图 HOLD 占 73–95% 淹没交易气泡）；图例显示 `HOLD（未下单）· N 个（已隐藏；勾选「显示 HOLD」查看）`；勾选后画小灰点（r=2.6 / opacity 0.35，压在底层）；Result 过滤时 HOLD 仍不参与；空态提示 `HOLD 已隐藏`；② 修 Logs 真 bug：`job start` 的 `strategies` 是逗号字符串（`"vp_trend,vp_range"`）而 decision start 是 list → 原 `(r.strategies||[]).join` 抛错被 catch 成「加载日志失败…」→ 加 `joinList()` 兼容；并把**渲染/数据错误与网络失败分开**（`日志渲染失败（不是服务问题）` 不自动重试；网络失败才「服务可能正在重启；自动重试中」）；③ Logs 路径跟随数据根（`#log-path` ← health.data_root；不再写死 `data/logs/app.jsonl`）；④ 侧栏新鲜度文案按数据根/loop 状态明确化（`回测最新决策 N 前` / `live 运行中 · 最新决策 N 前` / `最新决策 N 前（loop 未运行）` + tooltip 说明来源不区分 run once/回测/live）；tests：`PERF_HARNESS`（HOLD 默认隐藏/勾选/过滤）、`LOGS_REAL_HARNESS`（真实日志 strategies 字符串 + 重试 + 日志路径）、`APP_CONN_HARNESS` 参数化 3 种根/loop 态；tests 312 |
| 2026-12-15 | UX | Decisions 统计条紧凑化：原 10 个 pill badge（`padding:2px 7px` + 行距 6 + 容器 `8px 14px`，且左缘与筛选项 16px 不齐）→ 改为 `.d-summary` 紧凑文本行（badge 透明/无内边距、`·` 分隔、左对齐 `16px`、`7px` 上下、语义色保留、`role=status aria-live`、窄屏换行）；HTML 文本不变（`共 195` 等 token 保持）；加 template/CSS 断言；tests 312 |
| 2026-12-15 | UX | **旧版本横幅可操作化**：① `query.dataset_status` 增 `stale_range`（旧版本 decision 的 ts 范围 `{from,to,from_ts,to_ts,count}`）；② Decisions/Performance 共用 `datasetBanner`：旧版本按 symbol 列出 `旧策略版本/旧 read/旧 distill N 条 + 范围 + 共 N 个 ts`，按钮 **`刷新这 N 个（0 LLM）`** → `/run?symbol=…&from=…&to=…&refresh=1`（tooltip 解释旧版本含义；无范围时退回「去 Run 页刷新」）；③ Run 页 boot 解析 URL `from/to/refresh`：自动取消全量、填 From/To、预检、滚到 Backtest 窗口，状态行给 `已填入旧版本范围（N 个 ts）→ 预检：read 新建 X · decision 新建 Y（0 LLM）→ 点「计算」→「审计」`；④ 测试：`test_dataset_status_fresh_and_stale`（stale_range 单条 read + 策略旧版本）、`DECISIONS_HARNESS`（旧版本横幅+范围+深链）、`RUN_REFRESH_HARNESS`（深链填范围/预检/提示）；tests 313 |
| 2026-12-15 | UX | **修 Backtest 步长默认 bug**：`bParams()` 原先总是带 `step=bStep()`，而「决策间隔」下拉默认第一项是 15m → 首次预检/旧版本横幅深链预检会把窗口按 15m 网格切（XAUT 03:00→07:00 变 17 个 ts、8 个未读 15m → 会调 LLM + 混采样率警告）。改为：默认**不传 step**（后端用 symbol manifest 步长）；只有用户手动改过下拉才传；切换 symbol 重置为 manifest；`syncBStep` 仍把下拉同步到 manifest（30m）。测试：`BACKTEST_HARNESS`（b-step=2、默认 plan 不带 step=1/0）、`RUN_REFRESH_HARNESS`（深链预检不带 15m、下拉=2）；docs（backtest-sop 旧版本刷新注意「决策间隔」、operations）；tests 313 |
| 2026-12-15 | UX | 旧版本横幅补提示：`旧版本可能不在默认「最近 1 天」窗口内 → 请点上面的按钮带范围进入 Run 页（不要用默认窗口/侧栏 Run 重新进）；预检看到 合法 N 个 再点计算`；SOP 增「算了之后还是显示旧版本？」排查（默认 1 天窗口 `12-14 21:00→12-15 20:00 NZ` 不含旧的 `16:00→20:00`，预检会是 47 而非 9；以及步长默认 bug 修复后刷新页面即按 manifest 30m）；`DECISIONS_HARNESS` 断言；tests 313 |
| 2026-12-15 | UX | **预检防呆：旧版本不在窗口内**：`onBPlan` 并行取 `dataset/status`；`renderBPlan` 若 `stale_range` 未被本次窗口覆盖（非全量且 [from,to] 不含旧版本范围）→ 黄条 `该根还有 N 条旧版本（…，N 个 ts）不在本次窗口内 → 本次计算不会刷新它们` + 按钮 `填入旧版本范围（N 个，0 LLM）`（复用 `fillBExisting`：取消全量、填 From/To、重新预检、状态行提示确认 `合法 N 个`）；`RUN_STALE_WARN_HARNESS`；docs；tests 314 |
| 2026-12-15 | 配置 | **per-symbol 策略参数覆盖 + apply 永远 symbol-scoped**：`config/strategies/<name>/symbols/<SYMBOL>.yaml`（只写差异键；生效值 = global `config.yaml` ⊕ 覆盖）；`strategies.base.load_strategy_config/strategy_hash/load_strategy(s)` 带 `symbol`（**无覆盖时 hash 与旧版完全一致 → 现有 read/decision/audit 不失效**）；`keys.strategy_versions(names, symbol)`；decision/run/query（dataset_status、selection_health、decision_detail、current_versions）按 symbol 取当前版本；patch：`make_strategy(..., symbol)`、selection 当前版本按 symbol、`apply_overrides` 策略写 `symbols/<SYM>.yaml` + exit 写 `symbols/<SYM>.yaml`（新 `pipeline/symbol_strategy_patch.py`、`pipeline/config_patch.py`；未知键报错、写后回读校验/回滚、跳过等于当前生效值的键、`scope=symbol:<SYM>`、`affected_symbols=[symbol]`、下一步只当前 symbol）；LLM prompt/evidence 展示该 symbol 生效配置并说明 apply 只写 symbol；`pipeline_api._current_config` 增 `params/params_global/params_override/param_sources/global_strategy_version/scope=symbol`；UI：生效参数 chips 标 `global`/`覆盖`、apply 确认/报告/术语改为 per-symbol；另支持 per-symbol `enabled: false`（`common.default_strategies/parse_strategies` 带 symbol；进化对禁用策略报错）；tests 更新 + 新增 `test_symbol_strategy_override_config_and_versions`、`test_symbol_strategy_enabled_override` → tests 316 |
| 2026-12-15 | 数据 | **history 派生自动回填（大窗口 28–29 天）**：`ensure_history` 检查 OI/LS/funding 覆盖 `max(start, now−29.4d)..now`；缺前段（43d raw 向前回填）或缺最新段（新 ts）→ 补拉合并（OI/LS 交易所只留 ~30 天，30d 整会被 400 拒 → 29.4d 余量）；新增 `test_ensure_history_backfills_derived_head_and_tail`；实测 43d raw + 29.4d 派生：合法 ts ≈ **1409/symbol**（~29.3 天，11-16→12-15）；`read --all --dry-run`：XAUT reused 48 / would_call 1361（最新 9 条因派生补齐重读），BTC reused 140 / would_call 1269（最新 7 条），合计 ~2630 次 ≈ $5.3、串行 ~6.5h；docs/backtest-sop「大窗口回填」；tests **317** |
| 2026-12-15 | UX | **修「改 From/To 后直接点拉 raw/计算/审计/进化」用旧预检范围的坑**：`onBPlan` 记录 `bPlanKey=bQs(bParams())`；新增 `withBPlan(fn)`——当前字段与最近预检不一致时先自动预检再执行（`onBRaw/onBRun/onBAudit/onBEvolve` 全部走它）；预检框新增「拉 raw 范围（按当前 From/To 预检算出；改 From/To 后先预检/直接点会自动先预检）」；`RUN_DIRTY_PLAN_HARNESS`（改 From/To 不预检直接点拉 raw → 先预检且 history 用新 fetch 范围；再改直接点计算 → 用新网格）；docs backtest-sop「顺序很重要/常见坑」；tests **318** |
| 2026-12-15 | UX | Backtest 窗口文案澄清：`最近 N 天` 标签加「（From 留空时生效）」+ tooltip（From 填了 → 忽略此项、留空/任意值都行；To 留空 = 最后一根已收盘）；docs backtest-sop 同步；tests 318 |
| 2026-12-15 | UX | **修预检 From/To 被静默忽略**（真 bug）：前端 `bParams` 发 `from`/`to`，而 `/api/backtest/plan` 只认 `ts_from`/`ts_to` → 填了 From/To 仍按「最近 N 天」算（48 个 ts、12/14 22:00→12/15 21:30 NZ、请求 48/跳过 0；拉 raw 也只补默认窗口尾部）。修：前端预检改发 `ts_from`/`ts_to`；后端 plan 兼容别名 `from`/`to`（旧缓存页面/外部调用）；`test_backtest_plan_preview` 增别名等价断言；`RUN_REFRESH`/`RUN_STALE`/`RUN_DIRTY` harness 改为断言 `ts_from`/`ts_to`（不再是可被忽略的 `from=`）；实测 XAUT `ts_from=2026-11-16T00:00:00Z`&`ts_to=2026-12-15T08:00:00Z` → 窗口 11-16→12-15、请求 1409、跳过 1300（raw 未补前段时合法 109；拉 raw 后 ~1409）；tests 318 |
| 2026-12-15 | 数据 | **修逐点 ensure 的历史 ts 派生回溯 bug**：`run` 对每个 ts 调 `ensure_window_history`（`end_ms=ts+15m`）；`ensure_history` 之前用 `end_ms` 当"现在"算 OI/LS 的 30 天回溯 → 历史 ts（11-16..11-29 约 630 个）每次都以 `ts−14d`（如 11-02）作 `startTime` 请求 OI/LS → 400 -1130 → 重试 + ERROR 日志（best-effort 不中断、不写坏数据，但拖慢+刷日志）；且 BTC funding 被多补了 11-02 前段。修：回溯基准改 `wall_now`（真实当前时间），窗口整体早于 30 天则不请求；目标 end 仍用 `end_ms`（历史 ts 只补到 ts）。新增 `test_ensure_window_history_historical_ts_no_invalid_derived_start`（历史 ts 逐点 ensure → 0 网络；新 ts 补派生 startTime ≥ wall−30d）；真实 backtest 根严格 client 验证 BTC/XAUT × 5 个 ts 均 0 网络请求；tests **319** |
| 2026-12-16 | 工程 | **T1 删 Gemini**：移除 `ai/gemini_adapter.py`、`google-genai` 依赖、`GEMINI_API_KEY`（.env 注释 / .env.example 删）、`_convert_gemini_tool`/logger 死代码；`AIFactory` 仅 DeepSeek（未知 provider 报错；读 `system.yaml → llm` 的 provider/model/base_url/api_timeout_seconds，兼容旧形状）；`read._build_client` 直接传 sys_cfg；`AbstractAIClient.generate_content` 增可选 `max_output_tokens`（DeepSeek 映射 `max_tokens`）。**T3 DeepSeek config 方案 A**：`system.yaml → llm` 增 `base_url`/`api_timeout_seconds`/`advice.{temperature,max_output_tokens,thinking}`；`evolution.propose` 读 advice 配置（默认 = 旧行为 0.2/无上限/关 thinking）并把 params 记录到 advice/报告；**read 采样留代码常量**（`READ_TEMPERATURE=0.3`）→ 不引入 `read_params_hash`、不改 read_key/旧数据/schema。**T2 schema**：3 个 schema 每个参数加 `why`（域的依据，非统计证明；不改变行为）；`apply_overrides` 写盘前 `clean_overrides` 二次校验（未知键/域外/枚举/注入 enabled/allowed_macro/partial_tp → 拒绝且不写文件）+ 测试。**T4 每策略 baseline**：`query.selection_health` 增 `by_strategy`（产生/被选中 orders、fills、closed、wins、win_rate、avg_r、total_r + train/test 拆分）；`/api/patches` selection 返回；Evolution 选择集渲染表格 + 判定 badges（可进化 / 数据不足 / 验收退化：test fills<门槛 → 验收公式退化，ACCEPTED 不可信）；EVOLUTION_HARNESS + flow 断言。另：修 `test_health_lists_strategies_and_logs_window` 时间炸弹（mock 日志固定 12-14，冻结 log_summary now）；tests **325** |
| 2026-12-16 | 运维/UX | **Ctrl-C 干净退出**：`core.request_shutdown()`（SSE 立即结束 + terminate 在跑 job/audit 子进程并记 `job done stopped`）+ `server.py --no-reload` 用 `_GracefulServer(uvicorn.Server)` 在 `handle_exit` 先调它 → 不再出现 `Cancel N running task(s), timeout graceful shutdown exceeded` / `CancelledError` traceback（此前是开着页面 SSE 长连接 + 2s 优雅关闭超时的纯日志噪音）；`--reload` 保持 uvicorn 管理；docs operations「Ctrl-C/退出行为」；run.html 术语补「各策略 baseline」「patch vs advice」；`backtest-sop` 补 patch vs advice；tests（SSE shutdown、request_shutdown terminate job/audit）→ 总 **327** |
| 2026-12-16 | UX | **Evolution 可读性**：① LLM 诊断/网格说明从 `.bt-meta .kv`（flex 两端对齐 + 等宽粗体 12px）改为 `.diag-card/.diag-block`（UI 字体 13px / 行距 1.75 / 独立卡片）；② `paramChanges/appliedChangeChips/proposalGridHtml` 由 `join("")` 改 `join(" ")` + 候选表 `.chg-list` → 修候选参数粘连（`target_source → microstructural_buffer_atr`）；③ 当前生效配置由 chips 改 `.cfg-table`（参数/生效值/来源；exit 嵌套覆盖 `trail.distance_r` 识别；悬停 doc）；④ patch 历史 Reason 改中文短结论 `reasonZh`（原始英文 reason 放 title、不再 `slice(0,72)` 硬截断；合并 模式+Strategy 为「来源/策略」列、Reason 允许换行）；docs operations/backtest-sop 同步；EVOLUTION_HARNESS 增 UX 断言（无粘连/诊断卡片/表格/中文 Reason） |
| 2026-12-16 | UX | **Evolution 可读性 2**：① 作用域行 `.cfg-scope` 加 flex+gap 并补空格/`· hash` → 修「exit 生效值hash」粘连；② 候选参数覆盖 chips → `.cfg-table`（参数 / 候选值 / 类别 策略·exit；与生效配置表一致；apply 跳过已是当前值的键）；③ 候选排名**默认收起**（标题+「展开候选排名（N 个）」；展开后来源筛选/显示全部/test 仅 chosen；按 run 记忆、切报告重置）；④ 「带入网格」改名「带入网格编辑器」+ title/hint 说明（复制到网格编辑器并切网格 tab；不自动运行/不改配置）；⑤ run.html 术语补「带入网格编辑器」「候选参数覆盖 / 候选排名」；operations/backtest-sop 同步；EVOLUTION/CONFIG_GATE harness 增断言（覆盖表、默认收起、展开/收起、切报告重置） |
| 2026-12-16 | UX | **最近审计空间优化**：Audit 区「最近审计」默认收起为一行摘要（最近 8 条已定计数 TP/SL/no_fill + 最新一条时间/结果/P&L/策略/方向/Bars/查看链接）+「展开最近审计（N 条）」按钮；展开才显示明细表；按 symbol 切换重置、同 symbol 轮询保持展开状态；8 = 前端 `loadAudit` 的 `?limit=8` 展示上限（后端默认 10/最大 200，不是业务规则；计数只统计这批，全部统计见覆盖 tiles）；run.html 术语补「最近审计」；RUN harness 增断言（默认收起、展开/收起、摘要计数）；docs operations/backtest-sop 同步 |
| 2026-12-16 | 性能/UX | **Run 页慢的根因 + 优化**（实测）：页面/静态不慢（4ms/2–3ms）；慢在 ① `decision_rows` 每次全量读 ~4200 个产物 JSON（0.3–0.7s/次），被 health/gate/patches/SSE/dataset_status/audits_status/history 反复调；② `/api/stream` 在 async 生成器里同步调 health+gate（~1s/2s）阻塞事件循环；③ boot 时 onConn + health 回调各加载一遍（patches×2/dataset×4/audits×2/history×2）；④ `stages.audit` import 链经 `analyzer.__init__`→`chart_generator`→matplotlib（只读 home 时每进程重建字体缓存 +15–20s，实测 21s→1.1s）。修：`query.decision_rows` 进程内缓存（签名=三目录最大文件 mtime+数量 + exit hash + 路径；新/被覆盖产物自动失效；warm 5–16ms，health/gate 0.5s→~35ms，dataset 0.29s→~50ms，selection_health 0.4s→~176ms）+ 单测；SSE `asyncio.to_thread` gather；boot 去重 (`runBooted`)；延迟导入 matplotlib（`analyzer.ChartGenerator.__getattr__`、`read.py` 渲染时 import）+ `src/__init__.py` 持久可写 `MPLCONFIGDIR` + 防回归测试；**Run once** 移出主流程→页面底部默认收起折叠（`runonce-fold`，展开才 loadRecent；API/CLI 保留）；**术语** 15 条→8 条「口径速查」（单项说明已内联，完整版 docs）；模板/JS/docs/tests 同步 |
| 2026-12-16 | UX | **Run 页 label/copy 精简**（不改行为）：① 最近决策 5→**3 条**（+「全部决策 →」链接；Run once 折叠内按需加载）——5 是任意值，3 条足够看近期样本，1 条太少、更多去 Decisions；② 去掉冗余计数：「展开候选排名（N 个）」→「展开候选排名」、「展开最近审计（N 条）」→「展开最近审计」（摘要/表格已有）；③ 精简冗长 hint：Backtest/Evolution/Audit 头注、LLM 说明、候选排名/候选参数覆盖/基线 vs 候选/各策略 baseline/当前生效配置/patch 历史、Audit 覆盖 sub、空报告提示等；④ 补一行「From/To 留空规则」+ Backtest `最近 N 天` 标签去括号（规则行解释）；⑤ 口径速查移到 Evolution 末尾（history 之后）；保留：安全确认框、UTC/NZ 注、0 LLM 口径、apply 作用域/下一步、样本脆弱/验收退化、旧版本跳过、预检数据明细、tooltips；模板/JS/docs/tests 同步 |
| 2026-12-16 | 运维 | **修 Ctrl-C 后的假 traceback**：uvicorn 0.49 `capture_signals` 在优雅关闭后 `signal.raise_signal(SIGINT)` → Python 3.14 `asyncio.run` 抛 `KeyboardInterrupt` 逃出 `_GracefulServer.run()`（日志已 `Application shutdown complete / Finished server process`，数据/任务无影响，纯噪音）；`server.py main()` 包 `try/except KeyboardInterrupt: pass`；实测（8092 临时服务 + 开着 SSE + SIGINT）：日志 13 行、0 处 Traceback/KeyboardInterrupt/CancelledError，正常退出 |
| 2026-12-16 | UX | **最近审计 8→10**：前端 `loadAudit` 的 `?limit=8` 是当初随手写的展示上限（后端默认 10/最大 200，无业务含义）；改成 `limit=10` 与后端默认一致；摘要“最近 N 条已定”动态取实际返回条数；RUN harness 增断言 `audit-history?limit=10`；docs operations/backtest-sop 同步 |
| 2026-12-16 | UX | **LLM 说明框（j-llm-note）收紧**：`.llm-note` padding 7px 10px、正文 line-height 1.55、勾选行 margin-top 4px；去掉重复的「不勾时手填网格不参与；勾选则一起本地评估作对照」副文案 → 收进 checkbox 的 title；消除中部空隙；模板测试同步（「同时评估当前网格（对照）」保留） |
| 2026-12-16 | UX | **删除「怎么读报告 · 口径速查」折叠**（`j-help`/`.glossary` 从 run.html 与 app.css 移除；跨区块口径留在 `docs/backtest-sop.md`，单项操作已内联 hint/tooltip；模板测试改断言不存在）；**Run once 折叠样式**：加 `margin-top: var(--sp-4)`（之前 `<details class="card">` 无外边距、与 Evolution 卡片贴一起）；展开图标由 `▸/▾` 小三角（像 Run 菜单 play 图标且太小）改成 CSS chevron 折角（6px + 1.5px 边框 ≈9px，open 旋转 90°，hover 变亮，`align-items:center`）；docs operations/backtest-sop 同步 |
| 2026-12-16 | UX | **LLM 说明框 → 单行 checkbox + 可折叠「ⓘ 证据范围」**：常显长句移除（仍保留在 DOM 的折叠里，测试断言「不给 test 结果 / 不重读 read」）；`#j-llm-note` padding 6px 10px、单行高 ~30px；证据折叠默认收起、点击展开（触屏/无障碍可用，比纯 tooltip 好），展开后整段占一行；checkbox 的「不勾不参与」说明保留在 title；docs operations 同步 |
| 2026-12-16 | UX | **LLM 说明框定版**：padding 6px 10px→4px 8px、margin-top 12px→8px（关闭高度 ~23px）；`ⓘ 证据范围` 从 `<details>` 改为**按钮 + 行下独立 body**（`aria-expanded/aria-controls`，JS 切 `hidden`）→ 展开时证据固定在整行下方，ⓘ 按钮不再从 checkbox 右边跳到下一行；docs 同步；harness 模拟开/关断言 |
| 2026-12-16 | UX/运维 | **Logs 重做 + 修 error 卡假 0**：根因=页拉 `limit=1000` 而 summary 统计 `read_logs(5000)`，97 个 error 在更早位置（最后 1000 行 0 error），且点 ERRORS 卡把时间窗清成「全部」→ 全部 0；修：API `limit` max 2000→5000、页拉 5000（与 summary 同源）、点 error/warn **保留当前时间窗**；实测 24h summary 97/3 == 本地筛选 97/3，3214 行 / 709KB / ~12–38ms。**自动刷新默认关闭**（模板去 checked；手动刷新；勾选后 10s 且页面隐藏暂停；localStorage 记选择）——新增 `/api/logs?limit=5000` 单测。**健康卡 6→4**：状态（SERVER+LIVE 合并）、异常（error/warn 拆成两个可点 chip，保窗口/再点取消）、LLM 读盘（点卡筛 read）、最近任务（JOB+最近审计，去掉 Audit 页已有的 resolved/open/pending；点卡筛 job）；CSS `.health-chip`/clickable；LOGS_HARNESS/模板/flow 测试更新；docs operations 同步 |
| 2026-12-16 | UX | **Logs 卡片再简化**：去掉 READ/最近任务 的整卡点击 + 自动 `scrollIntoView`（之前点卡筛 component 并滚到表体中段，用户看不出滚到哪、不必要）；现在 4 张卡纯信息，只有异常卡的 error/warn 是按钮（保窗口切 level、不滚动）；`最近任务` 只显示最近 job（不再混入「最近审计 written」——`written`=该次 audit 新写入 resolved 条数；审计看 Audit 页/事件流）；READ 卡把 `fallback` 改成 `保守回退` + tooltip（含义：LLM 输出无法解析/不是 JSON → RANGE/HOLD，不算失败），事件流 fallback badge 也加 title；`fmtMs` ≥60s 显示分钟（最慢 609.5s → 10.2m）；移除 `auditBrief`/clickable CSS；LOGS_HARNESS/docs 同步 |
| 2026-12-16 | UX | **rc 人话 + 状态卡减负 + 侧栏调整**：① `rcTxt()`：job done 事件与「最近任务」卡把 `rc=0/-9/-15/-2` 映射为 `成功（rc=0）` / `被强制停止（rc=-9 · SIGKILL，Stop）` / `被终止（rc=-15 · SIGTERM，服务退出时终止）` / `被中断（rc=-2 · SIGINT）`（正数=失败 rc）；LOGS_HARNESS 加 rc=-9 行断言；② Logs 状态卡去掉 `v/commit/data_root`（侧栏已有），只留 `LIVE 运行中/未运行` + `服务启动 … · 最近 live …`；③ 侧栏：移除 `app-fresh`（回测最新决策 N 前/loop 新鲜度；数据新鲜度看 Backtest/Decisions），新增 `app-commit`（8 位短 commit，tooltip 完整 hash + 版本；`renderShell` 简化）；APP_CONN_HARNESS/模板/operations 同步 |
| 2026-12-16 | 配置 | **config 注释清理**（值不变、数据 hash 全部不变，已逐项比对：strategy_hash/exit_policy_hash/distill_version/visual_hash/prompt_hash/system_version 均同）：system.yaml（重写 LLM 说明：read 采样=代码常量+READ_VERSION、advice 可配、decision/audit 无 LLM；更新 stale 的目录布局/`window_bars`/`grid_step` 注释；删除过时 `cache/runs` 布局描述）；execution.yaml（修正 `taker_fee_rate`=单边 0.1%，audit 固定 0.0004 往返勿混）；visual.yaml（去 ASCII 大横幅，保留颜色/字段注释）；strategies vp_trend/vp_range config（去历史流水账、对齐）；exit_policy_schema + 2 个 strategy schema（`why` 说明移到头部）；symbols BTCUSDT/XAUTUSDT（修正 exit 覆盖注释：BTC start_r 0.5；XAUT breakeven 1.5 + distance_r 1.5）；vp_trend/symbols/XAUTUSDT.yaml 注释；删 `config/.DS_Store`；**未动** `distill.yaml`（system_version 原始字节 hash 特例）与 `prompts/*.md`（原文 hash / prompt 内容）；docs operations 增「注释安全性」说明 |
| 2026-12-16 | 测试/配置 | **apply 后测试稳健性**（真实 XAUT override 生效后 17 个测试挂）：① `scripts/build_mock.py` 原先用 `keys.strategy_versions(STRATEGIES)`（不带 symbol）→ 真实 apply 后 mock decision 全成旧版本；改按 symbol 取版本（`strategy_versions(STRATEGIES, sym)`，XAUT patch 也用 XAUT 版本）；② `test_patch_evolution` 的 `tmp_project` 归一成测试基线（去掉 strategies per-symbol 覆盖；XAUT exit 复位 breakeven 1.5/trail 3.0），写回/版本测试与线上是否 apply 解耦；③ `test_dashboard_flow` 的 current_config/版本断言改动态（读 `load_strategy_config` / `load_exit_policy` / `strategy_hash(sym)`；`dataset_status` 用 per-symbol versions）；④ LLM 证据断言动态读 `load_exit_policy("XAUTUSDT")`；全部 329 passed |
| 2026-12-16 | 计划/验证 | **验证校准计划落盘**（`docs/validation-plan.md`；全部待开工、等用户逐项号令）：背景=刷新后两 symbol 均负期望（XAUT −5.94R/23 fills，test 3 笔 0 胜；BTC −12.88R/126 fills，test +5.46R 单段）、审计费率口径（TAKER_FEE=0.0004/边）与执行层（0.001/边，用户确认）不一致、SL 占比 81%/87% 且 avg risk 仅 0.68%/0.32% → 初步敏感性 0.001/边+SL buffer 后 BTC −44.18R、XAUT −18.66R。计划：P0-1 成本/口径校准与敏感性（0 LLM 只读）；P0-2 walk-forward/多折 + regime/方向 + 「读错方向 vs 止损太紧被扫」归因；P0-3 特征/规则基线（0 LLM）；P0-4 审计口径定稿（有条件，bump AUDIT_VERSION 0 LLM）；P1-1 read 稳定性（少量 LLM）；P2-1 dry-run；P3-1 极小仓；P4 更多数据/上层实验；上线门禁草案 + 数据/版本/回滚纪律 + 工作方式（一次一项、等号令）。本轮只落盘文档，未执行验证脚本/未改口径/未动数据 |
| 2026-12-16 | 验证 P0-1 | **成本/口径校准完成**（`scripts/validate_costs.py` + `docs/notes/validation-p0-1-costs.md`；只读 0 LLM，未改数据/config/audit）：旧口径重放与磁盘 audit 0 mismatch；主口径（fee 0.001/边 + SL buffer）BTC −12.88→**−48.94R**、XAUT −5.94→**−19.00R**；零费率+SL buffer 仅 +2.18/+0.31R（毛 +5.28/+2.07R），打平费率仅 0.005%/0.002%/边（实际 0.1%/边，差 20–50×）；fee_R=2·fee·entry/risk、avg risk 0.68%/0.32% → 0.1%/边 ≈ 0.37R/0.77R 每笔；BTC 正收益只在 F3/test（audit +4.15R → 主口径 −3.58R），XAUT 三折逐折恶化；结论=当前毛 edge 远小于成本，调参/降费无解，需提高单笔 edge/降换手/放宽 risk/换策略数据周期；P0-1 完成，待 P0-2 |
| 2026-12-16 | 验证 P0-2 | **归因分析完成**（`scripts/validate_attribution.py` + `docs/notes/validation-p0-2-attribution.md`；只读 0 LLM）：**BTC** SL 102=初始27/moved75；初始 MFE<0.25R 15/27、≥0.5R 0；moved_loss_reduced 48 单 −20.89R audit(−31.12 live)；SL 后 24h 回 TP 68/102（moved 57/75）；risk/ATR 中位 1.25 → 主要是 breakeven/trailing 过紧 + 初始 SL 方向/入场无 edge。**XAUT** SL20=初始10/moved10；SL 后 24h 回 TP 8/20（moved 7/10）。**read.macro 方向准确率≈50%**（BTC 49–53%、XAUT 33–46% orders），BTC 订单 206/222 TREND_DOWN；chosen 方向 ≈50%。**执行真实性**：live loop 单仓位（pending/open 不接新单），回测/audit 全订单独立；近似单仓位过滤后 BTC accepted 108/222、live R −22.18（全 −48.95）、XAUT accepted 20/40、live −9.36（全 −19.00），跳过单均为负贡献 → 仍负但回测多算约一倍订单/费用。多折：BTC audit +4.15 仅 F3/test→live 全负；XAUT F1 正→live 负、test 3 笔 0 胜。→ 进化 v2 应先改评估口径（cost-aware + 单仓位 + 多折门禁），再调 exit/策略；read/distill 暂不投入 |
| 2026-12-16 | 验证 P0-3 | **特征/规则基线完成**（`scripts/validate_rule_baseline.py` + `docs/notes/validation-p0-3-rule-baseline.md`；只读 0 LLM，同 ts/策略/exit/成本）：规则 read（features 合成：regime+EMA macro；micro 动量/纯 macro）驱动当前策略 vs LLM read。**BTC**：rule_momentum 112/57 audit −2.13R/live −18.47R、rule_macro_only 330/155 −22.51/−69.84、LLM 222/126 −12.88/−48.95；方向正确率 2h/8h：rule_mom 50.0/65.2%、macro_only 60.0/60.3%、LLM 48.6/52.7%；macro 一致 71.8%、趋势方向一致 92.3%。**XAUT**：rule_mom 26/17 −18.64/−63.38、macro_only 92/59 −49.02/−153.20、LLM 40/23 −5.94/−19.00；方向 2h/8h：38.5/53.8、40.2/33.7、37.5/35.0。单仓位近似：rule_mom BTC accepted 58/112 live −14.73；XAUT 14/26 −26.13。结论：LLM read 无稳定方向增量（BTC 规则更优；XAUT 小样本 LLM 少亏但方向≈随机）；features 有弱信号但覆盖不了成本；暂不投 read/distill，先改评估口径/成本/exit/策略 |
| 2026-12-16 | 进化 v2 提案 + P1-0 预研 | 只读 0 LLM 探索（未改 config/代码/数据/audit；待用户拍板）：**P1-0a exit 扫描**（`scripts/validate_exit_scan.py`）：固定当前订单只改 exit，BTC base live −48.95R → `loose_2_2_2` −27.11R（gross +5.28→+22.09；acc 单仓位 −22.19→−0.83）、`no_be_no_trail` −31.54R；XAUT 改善有限（−19.00→−17.06）。**P1-0b 风险宽度×exit**（`scripts/validate_risk_scan.py`）：固定 LLM read，BTC `risk2.0x_loose_exit`（buffer 2.5/min_sl 1.0/BE2/trail2/2）46 closed → gross +20.53 / **net +9.45R**（train +7.02/test +2.42；acc +1.39；risk 1.14%；fee_R 0.233；breakeven 0.188%/边）；`risk2.0x` −7.92R；XAUT 各组合 3–5 closed/test 0 不足判断。**提案 `docs/evolution-v2-proposal.md`**：v1 六问题（旧口径/全订单非单仓位/验收单折小样本/搜索方向错/无毛 edge 门禁/报告缺成本）；v2 建议=fee 0.001/边+SL buffer+单仓位过滤+多折+breakeven/fills/fold 门禁；搜索空间优先 exit（BE/trail/partial_tp）+风险宽度（buffer/min_sl/min_rr）+降换手；read 暂不投（rule 基线 BTC 更优/XAUT 小样本）；kill gate；实施路线与 8 个待拍板问题 |
| 2026-12-16 | P0-4 审计口径 v2 实施 | 用户批准后实施（**未改 config 值/read/distill/decision；0 LLM；旧 audits 保留**）：`audit_cost_params(symbol)`（`execution.yaml taker_fee_rate=0.001/边` + `symbols/<SYM>.yaml sl_slippage_buffer` BTC10/XAUT1）→ `simulate_order(..., sl_slippage_buffer)` 对 SL 成交价再差 buffer（含 gap/partial 剩余 qty）；`AUDIT_VERSION 1→2`，`audit_key=H(audit, decision_key, exit_policy_hash, audit_params_hash(symbol), AUDIT_VERSION)`，保留 `legacy_audit_key` 读旧 audit；audit payload 加 `cost_model`。`patch.py` 评估 baseline/candidate 同步 v2 成本并修复 audit_keys/基线查 audit 未带 symbol 的旧 bug；`query.py` 审计读取带 symbol；`build_mock` 同步 v2（live 额外不利滑点）；P0 脚本改用 legacy key 复现旧报告（mismatches=0）。重算 audit：BTC 222（126 closed：TP21/SL105/no_fill96）**−48.94R**、XAUT 40（23 closed：TP2/SL21/no_fill17）**−19.00R**（与 P0-1 live 场景一致）；旧 audits 保留；当前 XAUT 已 apply 配置未改（新口径 −19.00R，旧 ACCEPTED 不再成立；旧报告为旧口径历史）。tests 更新 mock 期望/audit key → **329 passed**。下一步：P0-5 评估层 v2（单仓位 accepted/多折/门禁/报告/UI/LLM evidence） |
| 2026-12-16 | P0-5 评估层 v2 + 可持续框架 | 用户授权后实施（0 LLM；未改 config 值/read/decision；未实盘）：**`src/pipeline/eval_v2.py`**：单仓位 accepted（live 状态机近似；busy=pending/fill/exit bar）、成本明细（net/gross/fee_R/avg risk%/breakeven fee/回撤/连亏）、70/30+3 折、门禁（test>baseline+1R **且 test>0**、**≥2/3 折 net>0**、accepted 总 net>0 且 train>0、accepted closed 总≥15/test≥5、breakeven fee≥0.0008/边、train/test 不同时反向）、fragile（样本小/少数大赢/单折集中/单仓位改变正负号）。**`patch.py`**：train accepted fitness；完整 range accepted/folds/test；报告加 `baseline.accepted/folds`、`chosen_eval`、`folds`、`gates`、`gate_thresholds`、`fragile_reasons`、`test_result_accepted`、`selection.accepted_*`；apply guard 拒旧口径报告（audit_version 不符）。**`query.selection_health` + `/api/patches`** 加 accepted/skipped/folds/cost_model/gate_thresholds；**Run 页**显示 v2 口径块与 selection v2 行；**LLM prompt** 加成本/门禁/exit-风险方向约束；新增 `tests/unit/test_eval_v2.py` → **334 passed**。**v2 复核**（`notes/validation-p0-5-v2-review.md`）：当前配置 BTC accepted −22.19R（all −48.94）/ test −2.12 / folds [−11.01,−8.67,−2.51]、XAUT accepted −11.04（all −19.00）/ test −3.26 / folds [−0.5,−5.6,−4.94] 均不过门禁。**定向网格**（`notes/validation-p0-5-grid.md`，BTC 11 组合×LLM/rule read，探索）：**无组合过最终门禁**；最接近：LLM r1.75_loose2_nopartial accepted +4.51/test +0.43/folds [−1.54,+6.77,−0.72]（仅 folds 1/3）；rule r2.0_loose2 accepted +1.99/test +0.49/folds [−0.25,+1.75,+0.49]（仅 fills 13<15）。→ **kill gate：28 天样本暂停参数进化；下一步需用户决定补 60–90 天数据（LLM 预算）或转策略/特征/周期/数据**；已落盘 `docs/evolution-system.md`（分层覆盖矩阵/门禁/每轮流程/无遗漏检查日历/分层实验协议/路线图）。已 apply 的 XAUT 配置未改（新口径 −19.00R，旧 ACCEPTED 不成立） |
| 2026-12-16 | 稳健性/健康自检/默认门槛 | 0-LLM（未改 config 值/read/decision；未实盘）：**`scripts/validate_v2_walkforward.py` + `notes/validation-p0-5-walkforward.md`**：近门禁 BTC 候选 4 周窗/6 折/bootstrap(5000)：LLM `r1.75_loose2_nopartial` 4w [−2.53,0.08,5.19,1.77]、6f [1.12,−2.65,−0.91,7.68,−3.75,3.03]、CI [−10.11,+21.04]、P=0.708；rule `r2.0_loose2` 4w [−1.33,−2.10,4.77,0.65]、6f [−1.33,1.08,−3.18,4.92,−1.42,1.91]、CI [−7.81,+13.12]、P=0.611；base P≈0.001 → 近门禁不稳健，**kill gate 确认**。**`scripts/system_healthcheck.py` + `notes/healthcheck-20261216.md`**：数据 up_to_date/stale=0；audit v2 覆盖 BTC 222/222、XAUT 40/40；cost_model 一致；旧 v1 audit 保留 222/40；当前配置 v2 不达标；patch 报告旧口径 4 / v2 0。**默认门槛对齐 v2**：`MIN_FILLS 5→15`、`MIN_FILLS_TEST 2→5`（patch CLI/API/UI 默认、LLM prompt 文案、测试同步；旧报告自带 5/2 仍按报告显示）；334 tests passed。docs：`evolution-system.md`（工具/当前状态/稳健性/健康自检/默认门槛）、`validation-plan.md`、README 已更新 |
| 2026-12-16 | 数据扩展计划/待决策 | 0-LLM 只读估算（`scripts/data_extension_plan.py` → `notes/plan-data-extension.md`；未补数据/未重读）：当前 29.4 天、48 ts/天；**关键阻塞：OI/LS 仅 30 天历史**（11-15 23:00 起；再往前 window_at 窗口不完整）；read 1416/1418 次、avg 8.0s、累计 3.1h/symbol、经验 ~$0.0019/次。估算：60d 新增 read ~2940 次 ≈ $5.6（$4.4–7.4）/6.5h 串行；90d ~5820 次 ≈ $11.1/12.9h；XAUT accepted 13/test 2 → 60d 预计 ~27/4（test 仍<5；90d ~40/6 才过 fills）；BTC 59/20 → 60d ~121/41。方案：A 前向累积（推荐；等 ~31d 到 60d、旧 read 复用）；B 回填 60d+放宽旧 ts 派生（bump distill_version → 全读 60d ~$10.9/12.8h；旧半缺 OI/LS）；C 历史 OI/LS 源（最干净，可行性未验证）；D rule-read 0 LLM（需 read 层架构；rule r2.0_loose2 最近门禁但周窗/bootstrap 不稳健）。结论：先不批回填重读；优先前向累积 + 0-LLM rule-read/策略变体 + 周检；XAUT 配置/实盘待用户定 |
| 2026-12-16 | 归档回填可行性 + 60d shadow rule-read | 0-LLM（**未改主数据根/未写 read/decision/audit/未调用 LLM**）：**`scripts/backfill_archive.py`**（Binance Vision：daily metrics 5m → OI=sum_open_interest / LS=count_long_short_ratio；monthly fundingRate；daily klines 15m/1h；只追加更早行、拒绝覆盖、备份+window 指纹校验；raw 提前 16d 补 14d macro 前导；liquidations 不回填）。验证：OI 与现有 API 24/24 完全一致；LS 中位 0.018%/0.008%（max 0.028%/0.020%）；funding 一致；阴影 `/tmp/bs_shadow` BTC 60d 回填 micro+3132/macro+783/OI+736/LS+736/funding+51，现有 window 指纹 `ddd27dded391` 不变，10-16 起旧 ts 窗口完整；`feature --all --step 2` 重建 30m 特征（2881 ts，0 LLM）；**`scripts/eval_rule_backfill.py` + `notes/validation-rule-60d-shadow.md`**：BTC 60d rule-read 8 候选**无过门禁**；base accepted −29.80R（4 周窗全负，P=0.0）；最好 `rule:r2.0_loose2` accepted −9.30R/test +3.53/4w [−5.66,−5.63,−3.43,+5.42]/6f 前 4 折负/CI [−23.85,+5.85]/P=0.108 → 28d 近门禁是近期 regime 段，60d 不成立；**kill gate 在 60d rule-read 上确认**；暂不值得花 $5.6 读 60d LLM。文档：`notes/plan-data-archive-feasibility.md`（方案 C 可行、原 OI/LS 阻塞解除）、`plan-data-extension.md`/`evolution-system.md`/`validation-plan.md`(P0-7)/README 更新；shadow `/tmp/bs_shadow` 可用于后续 0-LLM 结构实验；主数据根回填待用户定 |
| 2026-12-16 | E0–E2 结构实验（60d shadow） | 0-LLM 只读（`scripts/shadow_experiments.py`；shadow `/tmp/bs_shadow`；未改主根/read/decision/config/未花 LLM）：**E0** accepted 52、net −29.80R、zero-fee+buffer +0.91R、gross +2.77R（+0.053R/笔）、fee −30.71R（−0.591R/笔）、buffer −1.86R、avg risk 0.52%、breakeven 0.003%/边 → 毛 edge≈0。**E3** OI 变化无信号（相关≈0）；LS 弱负（24h Pearson −0.22/Spearman −0.07，高 LS 组 −2.27%）；funding<0 组 24h +0.25%/正 51.9%（n=337）但 base 仅 5 单；简单过滤 OI/LS/funding 均不过门禁。**E1** 10 个结构候选全负/不过：risk1.75x −15.92（test −0.85，P=0.006）、max_entry_1.0 −19.28、min_rr_2.0 −19.00、target_macro −55.13、no_market=base。**E2** 1h base −26.48 / risk1.75x −14.31；4h 12/4 单（−2.38/−0.02）样本不足；周期不解决。→ 当前策略族无成本后正期望；kill gate 停止参数/结构微调；下一步 E4 新策略逻辑/更长历史（120–180d 归档 0 LLM 测 4h/日线）或暂停重设计；不花 LLM。报告：`notes/exp-e0-baseline.md`、`exp-e3-derived-signal.md`、`exp-e1-structural.md`、`exp-e2-cycle.md` |
| 2026-12-16 | 周期架构调查/设计（未改代码） | 用户提出借换周期做可切换架构；调查并落盘 `docs/notes/design-timeframe-profiles.md`（**仅设计，未改代码/配置/数据**）：① 命名澄清：当前 micro=15m/macro=1h/决策 30m；下一步先 `1h_4h`（micro=1h/macro=4h/决策 4h），不直接跳 4h/1d；② 已自适应：prompt interval 占位、chart interval、pending_timeout→fill_window、manifest timeframes/step、ATR/R 策略/exit、audit cost params；③ 需改「时长→bars」：distill window 默认 336/240（且不在 distill.yaml、不入 hash）、grid_step、derived lookback（OI[-2:]/LS[-1:]/funding[-1:]）、vp_range.quality_lookback_bars=32、pending timeout、live/gate 决策间隔（写死 15m vs backtest 30m 不一致）、UI 标签；④ 只能显式配置+重校准：指标 bar 长度（EMA/RSI/KDJ/BB/KC/ATR/trend_lookback/volume_ma/cvd/vol_baseline/VP bins）、regime 阈值、策略 ATR/R 数值、pending 时长、派生 lookback、sl_slippage_buffer；⑤ 4 个 key/对齐缺口：distill_version 未覆盖 window/profile、audit_key 未含 fill_window/micro、read_key 未含 filled prompt/profile、live decide interval 未跟 manifest；⑥ 方案：Timeframe Profile（`config/timeframes/<id>/{profile,distill}.yaml` + 独立数据根 + manifest profile/hash）；legacy 15m/1h 保持现有 key 不变；新 profile `distill_version` 含 effective distill+profile_hash、read_key 含 profile、strategy_hash 含 profile 生效值、audit_params_hash 含 fill_window/profile、AUDIT_VERSION bump；⑦ 阶段 P1 resolver→P2 key/manifest/live 对齐→P3 归档扩展→P4 1h_4h 180–360d 重校准+rule-read→P5 视信号扩展；1d/4h 仅 BTC 且更后 |
| 2026-12-16 | Timeframe Profile P1–P2（周期架构落地） | **legacy 15m/1h 完全兼容**（`distill_version`/strategy/prompt/visual hash 快照不变）；新增 `src/pipeline/profile.py` + `config/timeframes/1h_4h/{profile,distill}.yaml` 骨架（micro=1h/macro=4h/决策 4h；windows 240h/840h→240/210 bars；pending 240min→fill 4；derived 4h/1h/8h；vp_range quality 480min→8 bars）。**P2**：`distill_version`（新 profile=effective distill+profile_hash）、`read_key`（+profile_hash；read 产物/profile stale）、`strategy_hash/config`（profile 覆盖）、`audit_params_hash`（+pending/fill/profile；`AUDIT_VERSION 2→3`；主根重算 v3：BTC 222/XAUT 40，0 LLM；all −48.94/−19.00 与 v2 一致；旧 v1/v2 保留；旧 v2 报告 apply guard 拒绝）、`manifest`（profile/profile_hash/decision interval；跨 profile 拒绝 → 独立数据根）、`live_runner/gate/pulse` 决策间隔由 profile/manifest 推导（legacy=30m，修 live 15m 错配）、`/api/health` profile、backtest plan profile/intervals/step_minutes/warmup_days（不再写死 ×15m/×1h、step×15、warmup 14）。测试 `tests/unit/test_timeframe_profile.py`。**未做**：P3 归档 4h/1d/任意天数、P4 rule_momentum read + regime/指标重校准、run.html 步长标签/其他 UI 字面量、1d/4h/XAUT profile。 |
| 2026-12-16 | Timeframe Profile P3–P4（归档/rule-read/校准/1h-4h 实验） | **0 LLM、shadow only**：① `backfill_archive.py --profile --fresh` 新根模式（monthly klines+daily metrics+monthly funding，warmup 35d；BTC 180d：1h 5193/4h 1299/OI·LS 5193/funding 621→`/tmp/bs_1h_4h_legacy`）；② rule_momentum read 生产化（`rule_market_read`、`RULE_READ_VERSION`、`rule_read_key`；read_key_for/build_read/current_versions/stale/run/plan 按 profile.read.mode 分派；0 LLM、无图表）；③ `scripts/calibrate_profile.py` 按 legacy regime 占比校准 1h_4h 阈值（trend .199/.389、vol 1.161/2.511、squeeze .976、volpart .962；CVD 保留 .25/.5）；**manifest 改绑 scheme_hash（数据形状）**，distill 重校准不要求新根；④ 全链路 1089 decisions/63 audits；`eval_profile_run.py`：accepted 24 closed、**net −7.10R、gross +2.65（+0.110/笔）、fee +9.75（+0.406/笔）、avg risk 0.646%、test −2.31、3/6 折与 4 周窗全负、bootstrap P=0.031、零基线门禁 FAIL**；对比 legacy 30m：每笔净 −0.296 vs −0.573、fee −0.406 vs −0.591、毛 +0.110 vs +0.053 → 高周期改善成本比例但毛 edge 仍 < fee；不迁移/不 LLM/不实盘。报告：`notes/exp-1h_4h-calibration.md`、`notes/exp-1h_4h-baseline.md`；测试 340。 |
| 2026-12-17 | Timeframe Profile P5：显式 profile + CLI + 命名统一（优雅度收口） | 回应「15m_1h 在哪」：取消隐式 legacy，所有 profile 显式：`config/timeframes/15m_1h/{profile,distill}.yaml`（当前生产；`config/distill.yaml` 变兼容软链→单一来源；`system.yaml data.profile: "15m_1h"`）与 `1h_4h/`（早期实验名；配置等价；180d 实验为旧 id 历史 shadow）。`key_era: legacy`（15m_1h）→ distill/read/strategy/audit/prompt/visual 哈希与旧完全一致（快照测试：`1-0f78ad4b75bd`、`102f9534a178`、`89191ec3b014`、`0c7a778b689f`）；`key_profile` 隔离 profile 身份；新 profile `key_era: profile` + `profile_hash/scheme_hash`。新增 CLI `python -m src.pipeline.profile list|show|validate|use|init`（脚手架/切换/校验/数据根与归档提示）；`run.html` 步长改通用 `N×micro`；`calibrate_profile.py`/`eval_profile_run.py` 默认 `--profile 1h_4h`；patch apply guard/filter 用 key_profile（15m_1h 兼容旧报告；新 profile 隔离）。测试 340；主数据根/健康检查不变（up_to_date=True；audit v3 222/40）。**不再优先周期探索；下一步策略+蒸馏审计（0 LLM）**。 |
| 2026-12-17 | P5b：profile 最小统一格式 + 根目录配置清理 | ① 两个 `profile.yaml` 统一为无注释/无 description/无空 overrides 的最小同构格式；`distill.yaml` 同样无注释同构（只 regime 值不同）；`profile.py` CLI 输出去掉 description。② 根目录去重：**删除 `config/distill.yaml`**；`system.yaml` 删 `data.timeframes`/`data.grid_step`（profile 覆盖生成）；`execution.yaml` 删 `pending_timeout_macro_bars`（pending 归 profile）；`load_distill_config`/`system_version`/`manifest`/`decision_interval` 全部走 profile；新 15m_1h 根 manifest 默认 step=2（30m）。③ 旧名清理：旧实验名全部改名（scripts/calibrate_profile.py、reports `exp-1h_4h-*.md`、docs/tests）；`/tmp` 旧 shadow 改 `/tmp/bs_1h_4h_legacy`。④ 标注残留：`data.derive.long_short_ratio_period=1h`（全局数据粒度契约）、`visual.chart_trendline.window`（仅图表视觉）；`config/strategies/*` 共享默认+profile overrides。测试 340；15m_1h 键/hash 不变；主根 up_to_date。 |
| 2026-12-17 | 策略 bar 数参数移 profile + 策略/蒸馏审计（0 LLM） | ① `vp_range.quality_lookback_bars` 从策略 config/schema/进化白名单移除；15m_1h/1h_4h 均在 profile 用 `quality_lookback_minutes: 480` 换算（32/8 bars；15m_1h strategy_hash 不变）；非 legacy profile 上 evolve/apply 加 guard（patch 仍写共享 config，避免污染 15m_1h）；`vp_range` 确认 bug 记录待修。② 审计 [notes/strategy-distill-audit.md](notes/strategy-distill-audit.md)：`vp_range` 确认失效（feature last 无 OHLC）且几乎不交易（BTC 3/222、XAUT 1/40、1h_4h 12/64）；订单 95–99% 来自 vp_trend；read.micro=HOLD 48–75%；BTC orders 206 SHORT/16 LONG；no_fill 43–53%；closed 126（TP21/SL105，win 27%）；MFE≥1R 30%、≥2R 3–4/126；bars_held 中位 2 根 15m；`target_source=macro` 取最近 macro 位非大目标；rule read 不用 VP；策略未用 KDJ/BB/KC/CVD/vol/OI/LS/funding（CVD 阈值从不触发）；VP 状态有初步区分（SHORT 且在 VAL 下 18% 胜率 vs VA 内 30%）。下一步 H1 VP 定义 read/regime、H2 修 vp_range、H3 入场机制、H4 exit 后置、H5 特征少而精；0 LLM。 |
| 2026-12-17 | Read/方向可信度审计（0 LLM） | 澄清生产方向=LLM read（rule=EMA/regime 仅 P0-3 基线/1h_4h shadow）；P0-2/P0-3 只测 1–8h≈50%；扩到 1–72h+base rate：BTC 29.4d（−43.6%）LLM macro 1–8h 50.5–51.2%、24h 47.3%、48h 39.4%、72h 45.0%；TREND_UP 24h 仅 4.8% 上涨（n=84，均值 −2.97%）；TREND_DOWN 24h 53.2%<base 58.6%；rule macro 48h 36.3%（同样差）；XAUT 无优势。归因：LLM 标签=近期动量外推（TREND_UP 前24h +4.46%，TREND_DOWN −3.25%），prompt 无 horizon/概率/失效条件，输入仅 1h/15m+摘要（缺 4h/1d、OI/LS/funding 序列、CVD/VP 演化）。→ 方向/read 为第一瓶颈，**暂停策略参数/exit 调优**；下一步 ① 0-LLM 方向基线（always/momentum/mean-reversion/EMA/VP-read vs LLM；29d+60d+180d）② LLM 输入审计+prompt 假设 ③ 有候选再批小预算 A/B；`vp_range` OHLC 修复/入场机制保留为诊断项。报告 `notes/read-direction-audit.md`；0 LLM；未改代码/配置/数据。 |
| 2026-12-17 | 方向基线对比（0 LLM） | 新增 `scripts/direction_baselines.py` + 报告 `notes/direction-baselines.md`：LLM/rule/动量/反转/EMA/VP 状态/always，在 BTC 29.4d（−43.6%）、XAUT 29.4d、BTC 60d shadow、BTC 180d 1h_4h 上按 1–72h、base-rate、扣费后 net、按周稳定性对比。结论：**无稳健方向源**——29d/60d 下跌市正 signed net 多为偏空 beta（LLM macro 24h 准确率 47.3%<base 58.6%、excess −11.2pp；rule −8.3pp；60d 全负 excess）；180d 较均衡下 rev 24h 准确率 +2.5pp 但扣费后 −0.31%，VP breakout net +0.11%/t2.7 但周均 −0.32%/33% 周正，26 周无源同时周均>0 且 >50% 周正；XAUT VP breakout 聚合 65.8%/net +0.56% 但集中在 1 周（周均 −1.02%/40% 周正）→ 不稳健；LLM/rule≈50%。→ 方向不可靠；策略/exit 搁置；read 重定义（风险/regime/关键位/波动）或更好 VP 假设+跨 regime 验证（LLM 需预算）或转非方向性/停。 |
| 2026-12-17 | A/C：VP read & XAUT VP breakout OOS（0 LLM） | ① `scripts/vp_read_experiment.py` → [notes/exp-vp-read-29d-60d-180d.md](notes/exp-vp-read-29d-60d-180d.md)：4 种 VP read（breakout/strict/poc_trend/poc_strict）替换 read（策略/参数/exit 不变；vp_range OHLC bug 未修）：29d/60d/180d 全部 FAIL；macro/micro 准确率 46–53%；`vp_breakout_strict` 29d −1.77R（9 closed）、60d −16.28R（vs −29.8）但 fills 不足/全负；180d 全部比 baseline −7.10 更差；`vp_poc_trend` 交易多+费用巨大（−53.6/−139.3/−43.0）。② `scripts/xaut_vp_oos.py` → [notes/exp-xaut-vp-breakout-oos.md](notes/exp-xaut-vp-breakout-oos.md)：直接 1h 滚动 VP（14d）+ XAUT 180d 归档：29d 原线索 24h 68.2%/net +0.65% 但周不稳（周均 −1.22%/50% 正）；**OOS 前段 06-13..11-15（3744 ts）24h 准确率 43.8–48.3%<base 52.9%、net −0.19~−0.30%、周均全负**；全段/BTC 同样失败 → XAUT VP breakout 被 OOS 证伪。结论：简单 VP 状态/read 无稳健方向 edge；不建议按此改策略；下一步 LLM 输入/任务重定义（预算 A/B）或更结构化 VP 假设（严格 OOS）或非方向性/暂停。 |
| 2026-12-17 | LLM-as-strategy 设计 + 薄 pilot（1 次 LLM 运行） | 设计稿 `notes/design-llm-strategy-and-evolution.md`：master（冻结契约）+ strategy brief（短、版本化）+ 全量蒸馏快照 → LLM 输出 action/entry/sl/tp → 确定性 validator → simulate/audit/eval；进化 patch 重设计：master 冻结、brief 人写不追加、patch 仅改有界结构化旋钮/从预注册变体库选择（禁止 prompt free-text append）；prompt_hash/model/validator_version 进 key；风险/exit/审计/费用不变。Pilot：`scripts/llm_strategy_pilot.py` + `scripts/eval_llm_strategy_pilot.py`；`labs/prompts/strategy_master.md` + `strategy_vp_structure.md`（hash 238c27c561d0）；BTC 180d 1h_4h every=2（8h 网格）545 ts；deepseek-flash temp0.2；token in 1.947M/out 1.995M。结果：HOLD 91/541（17%）、validator 0 拒绝、no_fill 279/397（70%）；accepted 117 closed、net −24.98R（gross +1.44/fee +26.42）、test −9.32、折/周窗全负、bootstrap P=0.006、门禁 FAIL；方向 4h 46.3%/24h 47.9% 低于 base；比 rule 基线（−7.10R）更差。→ LLM-as-strategy v1 不成立；不改生产架构/不实盘/不再调 prompt；回到暂停方向交易。报告 `notes/exp-llm-strategy-pilot.md`。 |
| 2026-12-17 | Tidy-up + 长期记忆 | 新增 `docs/notes/long-term-memory.md`（当前暂停状态、证据链、资产/重建、重启条件、可选方向）；README 顶部加当前状态与入口；`system_healthcheck.py` 结论改为「方向交易暂停/LLM 暂停」；pilot 原始结果归档 `docs/notes/evidence/llm-strategy-pilot-results.jsonl.gz`；清理 pilot 脚本 lint；`/tmp` shadow 说明见长期记忆 §6。测试 340；主数据根未动；无实盘/LLM 支出。 |
| 2026-12-17 | 主分支（main/双子星）分析 + 借鉴计划（只读） | 切换 main（`70795801`）只读分析后回 develop；报告 `notes/analysis-main-branch-twin-star.md`。记录：旧版 Session LLM 直出 `tactical_parameters{entry,tp,sl,holding}` + `calculate_trade_geometry` 工具 + Critic 18 codes/19 repair tags/2 轮≈5 次 LLM + MathChecker 只建议 + 13 维黑盒 confidence（致权威倒置/幻觉/漂移）；main 已重构为 LLM 只出 `{direction,template,thesis}` + Python geometry_builder（Shield Law/锚点池/front-run/max_entry/RR-first/kinetic；模板 pullback/dle/hit_and_run；momentum/sweep/liquidity_hunt 已删）+ veto V1–V5 + blocking math + 4 因子 confidence + Sniper gate（10 detectors/5 类、confluence、来源、cooldown、结构指纹、2min pulse）+ Evolver 白名单数值/prompt anchor/防过拟合。仓库无 session/audit 档案（data 只有 manifest/logs；data/prod/sessions 不存在），无法复算「方向不错」；docs 样本小且混合。**借鉴计划**：阶段1 因子/gate 诊断（0 LLM）→阶段2 确定性几何/veto/confidence 引擎（0 LLM）→阶段3 gate WAKE 才调 classifier（小预算、不碰价格）→阶段4 OOS 通过才整合 profile-aware 新策略族+审计/进化旋钮→阶段5 可选 Guardian；保留 profile/多周期、蒸馏、audit v3、eval v2、预算治理。未改代码/配置/数据。 |
| 2026-12-17 | 阶段 1–3（借鉴 main Sniper/Classifier/Geometry）实验，No-go | 阶段1 `scripts/stage1_factor_gate.py`（0 LLM，14 因子+gate 反事实；5 数据集；XAUT 180d 补 feature 1089）：无稳健因子/gate edge；分位 gate wake 10–20% 但子集无稳健 edge。阶段2 `scripts/stage2_geometry_engine.py`（0 LLM；main 式 pullback/dle/hit_and_run + 几何/veto + 确定性方向）：BTC 29d −21.97R、XAUT 29d −55.58R、BTC 60d −66.44R、BTC 180d −34.77R、XAUT 180d −60.70R（纯 SL/TP 同样全负；gross≈0，fee 压穿；方向≈base）；全部 FAIL。阶段3 `scripts/stage3_llm_classifier.py`（gate G9 WAKE BTC 98+XAUT 111=209 次；`classifier_master.md`+`classifier_brief_sniper.md`，temp0，0 失败，tokens 343.6k/170.3k，111s；LLM 只出 direction/template/thesis→阶段2几何/veto）：LLM 偏 pullback；BTC 5 单/3 closed −2.61R、XAUT 9 单/4 closed −4.19R；同事件确定性方向 −3.98/−2.35R；门禁全 FAIL。报告 `notes/exp-sniper-borrow-stages1-3.md`（+ 3 分报告、归档 `evidence/llm-classifier-wake-results.jsonl.gz`）。**No-go：不整合、不再投 LLM、维持暂停**；脚本/prompt 保留为研究基线。未改生产数据/旧策略/配置；无实盘。 |
| 2026-12-17 | 蒸馏 v2 侧车数据（VP S/R zones + derived 序列 + flow/micro；不改 legacy） | `scripts/distill_v2_probe.py` 收集 5 数据集（BTC/XAUT 29d、BTC 60d、BTC/XAUT 180d；~7.9k ts；`/tmp/distill_v2/*.jsonl.gz`；样本 evidence）并做 0-LLM 初诊：VP zones 平均 17–20/ts；nearest S/R 覆盖 68–88%/91–100%；OI/LS/funding+flow 100% 覆盖，liquidations 仍缺。zone 180d 有守住/突破结构但无方向 edge（resistance 守 61.8%@4h、support 51.5%@4h；方向≈0）；29d/60d support 做多亏/resistance 做空赚=下跌 beta；prior-window 小样本不稳；LS 与未来收益负相关/|收益|正相关、OI delta24 与收益负相关/|收益|正相关、rv24 与 |收益| 强正相关、cvd8 弱正 → 对波动/风险/regime 有价值，方向弱。**LLM 进不进看测试/策略**：先深化 0-LLM 诊断 → 决定进 feature v2/LLM observation；order 候选几何先 0-LLM；LLM raw 可观测性修复待做。设计 `design-distill-v2.md`、报告 `exp-distill-v2.md`。 |
| 2026-12-17 | 蒸馏 v2 深化诊断（0-LLM） | `scripts/distill_v2_deep.py` + `exp-distill-v2-deep.md`：VP zone vs 置换安慰剂（同分布相对距离+宽度）整体 held_w 接近（BTC29d support 15.3% vs 15.7%、BTC60d resistance 32.0% vs 35.8%）；prior support 在 XAUT29d 60.4% vs 28.1%（n=96）/BTC180d 68.5% vs 44.6%（n=92）略好但 BTC60d prior resistance 反向，线索不一致、小样本；strength_hi 略优但不一致；方向仍随 regime。derived/flow：rv24 高分位→未来 |收益| 5/5 更高且 OOS 5/5 同号；LS 5/5 |收益| 更高/收益更低；OI delta24 4/5 |收益| 更高、regime 依赖；cvd8 弱、funding/large_trade 不一致。字段取舍：P0 rv24/LS/OI（风险/波动语境，非方向）；P1 nearest S/R+zone 强度/触碰/角色/prior zones/VP evolution（LLM 语境+order 候选锚点）；P2 完整 zones/funding/large_trade/wick/cvd8 仅数据。下一步：zone 锚点候选几何 0-LLM 回测 + P0/P1 落 feature v2/observation + LLM raw 可观测性修复。 |
| 2026-12-18 | zone 锚点候选几何 0-LLM 回测 | `scripts/zone_order_probe.py` + `exp-zone-order-probe.md`：8 变体×5 数据集（zone_trend/zone_trend_r15/zone_trend_prior/zone_fade/zone_fade_r15/zone_fade_range_r15/atr_trend/atr_trend_r15）。zone 锚点提高可执行候选与结构 RR（fade 成交 65–85%、avgRR 1.7–5.7 vs atr 1.5），但默认 0.25 ATR 区间止损使 fee_R 失控（BTC29d zone_fade −78.90R/fee +93.61；BTC60d −241.17/+261.48）；加 min_risk_atr=1.5 后收敛仍全负且不优于 ATR 基线（BTC180d −8.77 vs −8.75；BTC60d −35.87 vs −36.63；XAUT29d −97.74 vs −30.23）；XAUT 因 ATR 小+taker 0.1%/边 fee_R≈/超过 1R，1h/4h 结构上不可行。结论：order 层必须带成本感知约束（最小风险距离/risk%、fee_R 上限、成本后 RR、目标覆盖费用）；高名义 RR≠好单；zone 只解决怎么挂，不解决该不该做/做哪边。下一步：fee_R 约束下候选几何+过滤 → P0/P1 进 feature v2/observation → LLM raw 可观测性修复 → LLM 小规模选择。 |
| 2026-12-18 | 成本感知候选几何 0-LLM 探针 | `scripts/cost_aware_order_probe.py` + `exp-cost-aware-order-probe.md`：原始 zone 候选 risk% 0.19–0.48%、fee_R 0.41–1.03R；加 min_risk_atr=1.5 + min_risk_pct(0.8/1.2/2.0%) + fee_R≤0.25/0.17/0.10 + net_rr≥0.8/1.0（C1–C4）后净亏收敛至 −2~−20R，但 60 行仅 5 行 net 正且全部 gate FAIL、折/周窗不稳；ATR 基线多数持平/优于 zone；XAUT 1.5 ATR 下 fee_R≈1R 不可行，需 risk 1.2–2.0% 宽止损且仍负。结论：成本感知硬门槛必须内置；名义 RR 不作标准；zone 无稳定增量；无选择 edge 前不再扩几何；下一步 P0/P1 落 feature v2/observation → 修 LLM raw 可观测性 → 小规模 LLM 选择。 |
| 2026-12-18 | Feature v2 落地（P0/P1 进 feature，新 scheme；legacy 不动） | 新 profile `15m_1h_v2`/`1h_4h_v2`（key_era profile、schema_version 2、derived lookbacks OI/LS 30h、funding 168h）；`distill.py` 仅 schema_version>=2 时追加 `features.v2={flow,derived_series,vp}`；`stages/feature.py` 透传；`tests/unit/test_distill_v2.py`；feature 构建 `/tmp/bs_15m_1h_v2`（BTC 1411/XAUT 1410）、`/tmp/bs_1h_4h_v2`（各 1089）；`scripts/feature_v2_stats.py` + `exp-feature-v2.md`：v2 present/flow/rv24/cvd8/OI/LS/funding 100%，zones 6.3–7.4，nearest S/R 52–74%/76–100%，liquidations 仍缺。legacy 15m_1h/1h_4h 输出/键不变；342 tests。prior-window/完整 zones 仍在侧车 distill_v2；read/LLM/策略尚未切 v2；下一步 raw 可观测性修复 → observation/read A/B → LLM 选择实验。 |
| 2026-12-18 | Config/Prompt/架构评审（只评审，未改配置/代码） | 新增 `docs/notes/config-architecture-review.md`：未用/误导项（实验 prompts src 0 引用；`liquidations: true` 实际无数据；vp_range `require_rejection` 因 feature.last 无 OHLC 行为无效；system.yaml 注释/两个 symbols 混淆）；建议不平铺 prompts、不全局重命名：全局 `config/prompts/`、策略 `config/strategies/<name>/prompt.md`、profile 可选 `timeframes/<id>/prompt.md`、实验 `labs/prompts/`；小修 `strategies/<name>/symbols/`→`overrides/`、`profile.strategy_overrides`→`strategy_defaults` 且优先级 global < profile defaults < symbol overrides、修注释/fallback；四大架构评估：TF profile 8/10、策略插件 7/10、symbol customize 7/10、进化 symbol overrides 8/10；P0–P3 计划。未改 config/代码，待确认。 |
| 2026-12-18 | 单策略 Run + Strategy Overrides 全局影响分析（只设计，未改） | `docs/notes/design-single-strategy-overrides.md`：推荐单策略 run；不建议删品种基线（precision/min_qty/slippage 是品种事实）→ `config/symbols`→`config/instruments/<SYM>.yaml` + `strategies/<name>/overrides/<SYM>.yaml` 的 `overrides.<domain>`（strategy/execution/exit_policy/read/任意外部 domain；schema/symbol/meta；deep merge/null 清除/未知透传/hash）；合并顺序 builtin<execution<instruments<profile defaults<strategy config<default override<symbol override；exit/execution strategy-aware → exit_policy_hash/audit_params_hash/decision_key/audit_key 变；单策略 decision schema v2 去 actions/arbitrate/others；impact 覆盖 keys/workflow/execution/dashboard/evolution/tests/scripts/docs；P0 兼容 resolver→P1 优先级/统一 patcher→P2 单策略 workflow+版本→P3 清理；待拍板 instruments 基线 vs 每策略复制、overrides 嵌套域 vs 顶层。 |
| 2026-12-18 | 单策略/overrides 设计复审 | 用户指出 per-symbol `config/instruments/<SYM>.yaml` 加/删 symbol 要多个 YAML；复审改为 **A′：单一 `config/instruments.yaml`（symbol 注册表+品种基线，加/删 symbol 改一条）+ `config/strategies/<name>/overrides/<SYM>.yaml` 仅差异存在**；per-symbol instruments（A 原形）不推荐；B 完全自包含（N 文件+lint）与 C symbol 单文件含 strategies 映射作为备选；更新 design-single-strategy-overrides.md §0/§2/§5、memory、README。 |
| 2026-12-18 | A′ overrides P0 兼容层落地 | `config/instruments.yaml`（symbol 注册表+品种基线）；`src/pipeline/overrides.py`（域 layout/default 层/未知域透传/校验/hash）；`symbol_config`（instruments⊕legacy symbols⊕override.execution）；`exit_policy`/`keys` 加可选 strategy（无 strategy=旧行为；vp_trend/vp_range 旧 hash 不变）；`strategies/base` 优先级 global<profile defaults<legacy symbols<override.strategy，strategy_hash 含 prompt.md/override hash；`scripts/config_validate.py`；`tests/unit/test_overrides.py`；352 passed。未迁移旧 config/symbols、未改 patcher、decision 仍多策略、dashboard/run/live 未切单策略（P1/P2）。 |
| 2026-12-18 | A′ overrides P1a | exit 基线迁入 `config/instruments.yaml`（旧 exit/audit hash 不变）；`load_exit_policy` 叠加 instruments.exit；新增 `src/pipeline/override_patch.py` 统一 patcher（单文件 overrides/<SYM>.yaml、domain 校验/深合并/原子写/备份/未知外部域）+ `tests/unit/test_override_patch.py`；360 tests。**P1b 待做**：apply_overrides/evolution 切新 patcher、dashboard/JS 路径文案、删旧 symbols 并回归；P2 单策略 workflow。 |
| 2026-12-18 | A′ overrides P1b | 删除 legacy `config/symbols/*.yaml`；`apply_overrides` 切新 patcher（单文件 overrides/<SYM>.yaml；先剔除与当前生效相同的键；old=生效旧值；exit-only 不改 strategy_hash）；`patch_selection`/`exit_policy_info`/`apply_patch_report`/patches endpoint exit hash strategy-aware；`effective_exit_values(...,strategy)`；exit domain 支持 flat trail keys；`strategy_hash` 排除 exit/execution override；dashboard tools configured 识别 instruments；测试更新；360 passed。剩余：run.js 前端路径文案、旧 patcher 清理、P2 单策略 workflow；v2 profiles 仍仅研究 shadow，生产默认未切。 |
| 2026-12-18 | A′ overrides P1c | dashboard run.js 路径/确认/来源 tooltip 切 `config/strategies/<name>/overrides/<SYM>.yaml`；stages/patch 移除 legacy patcher import；legacy patchers 标 DEPRECATED（仅兼容/测试工具）；JS harness 更新；360 tests。P2 单策略 workflow 待做；v2 profiles 仍 research shadow，生产默认 legacy。 |
| 2026-12-18 | A′ P2a 单策略入口 | `common.resolve_strategy`（多 enabled 必须显式 --strategy）；`decision.build_decision(single=True)`（恰 1 策略；payload 加 strategy/mode，保留 strategies 单 entry/actions/chosen 兼容 shape；key=decision_key(read,{name:ver}) 与旧多策略不同）；`run.run_one/run_many(single=True)`；`run.py` CLI `--strategy` 默认单策略、`--strategies` legacy 兼容；`tests/unit/test_single_strategy.py`；362 passed。P2b：dashboard/API 单选、清理 others/arbitrate、schema/key 版本决定、旧 artifacts 只读、scripts、新 shadow。 |
| 2026-12-18 | A′ P2b 单策略端到端 | 验证 single decision→audit；单策略 actions 单元素 → patch_selection others 空（无跨策略仲裁）；旧多策略 decision 仍只读兼容；不 bump DECISION_VERSION；`--strategies` 仅 legacy；dashboard/UI/loop 单选拆 P2c；`test_single_strategy` 增 single run+audit/legacy multi 兼容；363 tests。 |
| 2026-12-18 | A′ P2c 后端单策略 API | `/api/run/plan` `/api/run` `/api/backtest/plan` 加 `strategy` 单值（resolve_strategy/400 校验）；`/api/loop/start` 加 `strategy`（跨 symbol 校验同一策略）；`/api/core` run job `single_strategy` → `--strategy`；旧 `strategies` 保留；前端多选/移除 legacy 活跃路径拆 P2d；不 bump DECISION_VERSION；测试加 dashboard plan 单策略/非法/多值 400；364 passed。 |
| 2026-12-18 | A′ P2d 前端/loop 单选 | `run.js`/`run.html`/`live.js` 策略多选→radio 单选（保留 DOM 容器/选择器）；run plan/run 传 strategy=；backtest job 传 single_strategy=→--strategy；live loop POST strategy=；`_job_cmd` single_strategy 测试；JS job URL 断言更新；legacy `--strategies`/API `strategies`/arbitrate/others 保留兼容；不 bump DECISION_VERSION；364 passed。P2e/P3 清理 legacy + 新 shadow baseline；之后 LLM raw/strategy prompt/v2 observation。 |
| 2026-12-18 | A′ P2e 活跃多策略入口移除 | `run.py`/`decision.py` CLI 去 `--strategies` 统一 `--strategy`；`core._job_cmd` 只产出 `--strategy`（legacy 单值转换、多值 400）；`execution/loop.py` CLI 单策略；`decision.run(strategy=)`；`test_dashboard_flow` 更新；364 passed。保留 legacy-only：list API/arbitrate/others/旧 patcher/旧 mock artifacts；不 bump DECISION_VERSION。P3：旧 artifacts/mock/scripts 清理、单策略 shadow baseline、版本决策；之后 LLM raw/strategy prompt/v2 observation。 |
| 2026-12-18 | LLM raw 可观测性修复 | `AIResponse.finish_reason`；`_openai_utils` 解析；`MarketRead`/`read_market` 捕获 raw_text/reasoning/usage/finish_reason/prompt_text/attempts，空/解析/API 异常重试 1 次；`stages/read` 落 `llm` trace + `read.fallback`，`existing_read` 不缓存 fallback；不改 read_key/READ_VERSION；旧 reads 兼容；`test_read_trace`；367 tests。P3 旧 mock/arbitrate 清理与单策略 shadow baseline 顺延；下一步 strategy prompt/kind + v2 observation/read A/B 优先。 |
| 2026-12-18 | 策略 prompt/kind + v2 observation 接 read | `strategy_kind`/`load_strategy_prompt`（策略目录安全路径；prompt 进 strategy_hash）；`_feature_context` 仅 pack.v2 → 加 v2 块（legacy 不变）；`test_strategy_bundle`；371 tests；真实 smoke 1 次 v2 read（`/tmp/bs_15m_1h_v2` ts=1796052600000）：raw 669/reasoning 2105/usage 9585+725/finish=stop/prompt 25,499 chars，仅 shadow 产物。观察 v2 input tokens 偏大 → 推荐先裁剪 v2 prompt 摘要再 20–40 ts 配对 A/B；LLM/classifier 策略接入按测试/策略；P3/shadow baseline 顺带。 |
| 2026-12-18 | v2 read 配对 A/B（N=20）+ v2 digest 摘要化 | `read._v2_digest`（P0/P1+nearest S/R+zone 摘要）；`scripts/v2_read_ab.py`；`exp-v2-read-ab.md`：20/20 成功、0 fallback、trace 完整；macro/micro 一致 85%/75%；方向准确率仍远低 base（legacy macro 27/36/27%，v2 22/44/33%；micro 25/37.5/37.5% vs 12.5/37.5/37.5%；base 55/59/62%，N=20 下跌段）；tokens 10,689 in/1,292 out/读，prompt 中位 28.8k chars。结论：v2 富输入未带来方向提升 → 不支持为方向扩大 LLM 投入；若继续 LLM 先做 prompt 块级 ablation，优先非方向（波动/风险/regime）任务；P3 清理/单策略 shadow baseline 待做。 |
| 2026-12-18 | 单策略 shadow baseline 重放（0 LLM）+ P3 部分 | `scripts/single_strategy_baseline.py`（复制 backtest→/tmp，主根不动；复用 read；`build_decision(single=True)`+`simulate_order`；1/16 抽样 83 ts）；`exp-single-strategy-baseline.md`：vp_trend chosen 9/closed 5、net −1.30R（gross +0.26/fee +1.56）、门禁 FAIL；vp_range 0 单；单策略本身不产生 edge。旧 mock/arbitrate/legacy patcher 清理暂缓（旧 artifacts/测试依赖）；正式 baseline 待全量；LLM 方向仍不支持扩投入。 |
| 2026-12-18 | 单策略 1/4 baseline + P3b 旧 patcher 清理 | `scripts/single_strategy_baseline.py --every 4`（329 ts，0 LLM）：vp_trend 49 单/28 closed、net −3.19R（gross +7.39/fee +10.58）、test +4.79（9 笔）、门禁 FAIL；vp_range 1 单 −1.26R；单策略不产生 edge。`effective_exit_values` 移入 symbol_config；删除旧 patcher 模块；arbitrate/others/旧 mock 暂留；`DECISION_VERSION` 未 bump；371 tests。 |
| 2026-12-18 | P3c 收尾 | `patch_selection` 单策略绕过 others/arbitrate（旧多策略仍 legacy）；arbitrate.py/build_mock.py 标 LEGACY（保留）；**DECISION_VERSION 不 bump**；P0–P3c 活跃路径单策略完成；1/4 baseline：vp_trend 49 单/28 closed −3.19R，vp_range 1 单 −1.26R；371 tests。建议冻结平台/不做方向 LLM；非方向/ablation 仅新假设+小预算。 |
| 2026-12-18 | 平台冻结 + 全局 code review / prompt 优化 | 冻结记录 `platform-freeze.md`；过期路径/仲裁/费用注释修正；`decision.py` 单策略直取 action（不走 arbitrate）；`evolution.py` prompt 协议与源码清单改单策略/当前费用；`arbitrate.py`/`build_mock.py` 标 LEGACY 冻结；`evolution_advice.md` 重写（硬约束优先、祈使句、保留全部约束/异常/拒绝条件）；labs prompts 收紧；`market_read.md` 冻结不动（prompt 进 read_key；优化稿 `labs/prompts/market_read_v2_proposed.md` 未启用）；371 tests；可选全量 baseline `--every 1`；解冻需新假设+预算，优先非方向。 |
| 2026-12-18 | Step 1 Data v1 收口 | `liquidations: false`+注释（无公开接口/按缺失）；新增 taker LS/top LS 比例（新根、best-effort、不进 legacy 窗口/hash）；`data_qa`+`freeze_raw_data`（只读 QA+sha256；manifest raw_v1 ok=true）；`profile status/use --print-env`、env 覆盖警告、research/shadow 标记、`default_data_root`；`history` 多 symbol+注册表校验+`--profile/--data-root`；`config/timeframes/README.md`；377 tests。Step 1 自评 9/10；10/10 残留：仓库外 raw 归档包、旧根新增比例不可回补、全 stage 单命令 profile 参数、前向采集。 |
| 2026-12-18 | 命名/切换收口 + post-finalize TODO | env `TIMEFRAME_PROFILE`/`DATA_ROOT`（旧 `BINARY_STAR_*` fallback；新名优先）；所有 stage/loop/dashboard `--timeframe`（别名 `--profile`）+ `--data-root`；脚本 `--timeframe` alias；`profile status/use --print-env` 新名；docs/scripts/tests 批量迁移；新增 `scripts/archive_raw.py` 计划/旧数据删除+重拉/新根 `data/` 记入 `docs/notes/post-finalize-todo.md`；Step1 自评 9.5/10；全量 tests 见提交。 |
| 2026-12-18 | Step 2 Observation v1 | 新增独立 `observation` artifact/stage + `src/pipeline/observation/`：分组 JSON（timeframes.micro/macro + levels/positioning/regime/quality/params）；EMA8/21/55/200、RSI7/14/21、MACD/Stoch/KDJ/CCI/WR/MFI/ROC、ADX/ER/linreg、ATR/BB/KC/Donchian/RV/squeeze、量能/CVD/OBV/CMF/VWAP、VP/zones/rolling/prior-day、S/R 带、四类背离、形态/事件、OI/LS/funding/OI-price、regime/cross；`config/observation.yaml` + per-profile 覆盖；key 含 window+全量 derived hash+obs_version；不改旧 feature/read/decision key；旧根 27.4KB/obs、~0.13s/ts；tests 393；config_validate 校验四 profile。未接 Step3；residual 见 design 文档。 |
| 2026-12-18 | Step 2 增强 + Snapshot + 数据清单 | Observation v1 增 Stoch RSI、session/UTC-day VWAP、Fib/整数关口（levels bands）、显式 BOS/CHoCH、更多 K 线形态、跨品种 BTC↔XAUT（`data.cross_assets`；ratio/corr/beta/RS/lead-lag；peer hash 进 key）；`src/pipeline/snapshot.py`+`scripts/snapshot.py`（Step2/Step1 文本快照；PNG 仅 runtime 临时生成、不落盘；旧 chart/read 不变）；`scripts/data_inventory.py`→`data-inventory.md`（Step1 行/字节/字段；Step2 33–35KB/obs、~1539–1685 指标叶子；投影 46–49MB/symbol）；docs design-step2/snapshot-generator；tests 见提交。 |
| 2026-12-19 | Step2 批处理缓存/并行 + 周期覆盖 | `HistoryCache`（run 内一次读全量 raw/derived 切片，与 loader 等价、带锁）；`run(workers)` 大批量 fork 进程池/小批量单进程，失败隔离，输出与单 ts 一致；CLI `--workers`；24 ts 实测 4.5s→0.72s@4；`config/observation.yaml` 可选 `micro:`/`macro:` 覆盖（只影响该 tf 指标/结构；levels/positioning/cross/regime 全局）；`config_validate` 校验；文档更新 design-step2/snapshot-generator/memory 等；tests 见提交。 |
| 2026-12-19 | Step2 选择性配置化 + Observation overlay charts | 新增 config 旋钮（levels.weights、touch_bars、fib basis、round tiers、pattern thresholds、cross state thresholds）并校验/测试；`obs_chart.py` 4 presets（structure/volatility/levels/events）以 Observation overlays 渲染（VP/S/R/Fib/round/prior-day/BOS/divergence；K线/量 raw；EMA/BB 用 params 重算；去空 liquidation/旧 trendline；标签外置避让）；`--preset`；`source=raw --png` 保留 legacy chart；samples 重生成（UTC 15:30 修正）+ 样例图；data-inventory 重生成（33.7/36.1KB；投影 46.6/50.0MB）；docs 更新；tests 见提交。 |
| 2026-12-19 | 删除 Step2 文本 digest（新 snapshot 只用 JSON+PNG） | 移除 `snapshot.py` 的 `_tf_digest`/`observation_digest`/`build_raw_from_window`/`source=raw`/text 字段；`render_snapshot` 仅 Observation → JSON metadata + `--png` overlay presets；CLI 输出 metadata JSON（无 `--source`/`--json`）；samples 只留 JSON+PNG；旧 `chart.py`/legacy read 不动；测试更新、文档/记忆同步。 |

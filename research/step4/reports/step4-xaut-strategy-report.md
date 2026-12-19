# Step4-XAUT 策略研究报告（2026-12-19；0 LLM）

> **结论：找到 XAUT 自己的 research candidate v1 — `ema_macro_trend_xaut_v1`（strategy `ema_trend`）：macro 1h EMA 8/21 交叉 short-only + macro ADX≤28 + exclude extreme vol / squeeze；ATR2.0 / TP2R；full +13.917R（n55）/ dev +9.801（n42）/ val +4.116（n13）；PF 1.41；worst −1.94；maxDD −6.86；audit 全通过。**
> **它是 short-only、仅覆盖 2026-04→12 的 −23% 下行期、n 小、月度混合；不是 live/forward validated；不继承 BTC 参数。**

## 1. 数据与约束

- `data/XAUTUSDT`：12,161 obs，2026-04-09→2026-12-18；价格 4744→3641（**−23.3%**）；trend_down 4,931 / range 3,608 / trend_up 3,622；dev 9,092 / val 3,069；**无 old/new**（XAUT 2026-03-26 上市）。
- 另建 `data_xaut_1h4h/`（1,396 obs；micro=1h/macro=4h）做跨周期尝试；未采用。
- 0 LLM；`read_mode: none`（Step3 保留但不用）；无 partial/trailing；fixed SL/TP；market next-open；same fee/slip。

## 2. 探索路径（失败优先记）

| 尝试 | full XAUT 结果 | 结论 |
|---|---:|---|
| 15m micro EMA 基线/ADX/ATR/target 各变体（round1–7） | 大多 −1 至 −50R；short-only ADX22 ATR2.0 −1.06R（n25） | macro 15m 成本太高；long-only −12.4R；both −55R |
| squeeze / vp_regime | squeeze baseline −4.15R（n25）；vp −42R 级 | 全部负 |
| 1h_4h micro 1h / macro 4h 交叉 | micro −3.8R；macro age4 short +0.59R 但 dev 负 | 未采用（`xaut-1h4h-*`） |
| **15m_1h macro (1h) EMA 8/21 cross** | age1 short baseline **+2.968R**（n70；dev +2.889 / val +0.079） | 首个正候选；filters 前很薄 |
| **macro age1 short + risk filters** | **+13.917R**（n55；dev +9.801 / val +4.116） | **采用为 XAUT candidate v1** |

**关键发现**：XAUT 的成本/噪声主要在 micro 1h 以上仍偏高；**macro 1h 死叉后最早一档 short** 才有一点趋势 edge；audit 显示 **extreme vol / squeeze / ADX>30** 是主要尾部亏损源，加风险过滤后 dev/val 才都正。

## 3. 最终候选 `ema_macro_trend_xaut_v1`

- **signal_timeframe=macro**：macro EMA 8/21 cross，age≤1；short-only；`require_trend_ema=true`（macro close<EMA55）；macro alignment 不强制。
- **macro ADX ≤ 28**；**exclude micro vol_state=extreme**；**exclude micro squeeze**。
- ATR stop 2.0×（macro ATR）；TP 2R；market next-open；fixed；read_mode none；exit_overlay none；0 LLM。
- 配置：`config/strategies/ema_macro_trend_xaut_v1.yaml`；binding `config/strategy_decision.yaml → XAUTUSDT`；审计 `research/step4/reports/xaut-audit-final-*`。

| split | n | win | net R | gross R | fee R | avg R | avgWin / avgLoss | payoff | PF | worst | maxDD | TP/SL |
|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---|
| full | 55 | 54.5% | **+13.917** | +33.438 | 19.521 | +0.253 | 1.60 / −1.36 | 1.17 | 1.41 | −1.94 | −6.86 | 30/25 |
| dev | 42 | 54.8% | +9.801 | +25.432 | 15.631 | +0.233 | 1.55 / −1.36 | 1.14 | 1.38 | −1.94 | −6.86 | 23/19 |
| val | 13 | 53.8% | +4.116 | +8.006 | 3.890 | +0.317 | 1.76 / −1.37 | 1.29 | 1.50 | −1.76 | −3.21 | 7/6 |

- Funnel：enter132 / busy76 / active56 / filled56 / timeout0 / fill 100% / signal fill 42.4%；audit 全部 ✅（含 1 笔 market entry gap-through 真实 −1.94R）。
- 邻域（dev/val 都正）：max_adx30 +11.195（n59）；max_adx32 +12.530（n60）；exclude extreme+expanding +11.483（n50）；age2 +9.303（n69）；无 filter +2.968（n70）。
- 月度：04 +6.86、05 −0.39、06 −0.39、07 −3.79、08 +2.97、09 +4.59、10 +0.22、11 +4.34、12 −0.49；前半 +3.51 / 后半 +10.40。

## 4. 风险 / 限制

- **short-only + 单一 ~9 个月下行期（−23%）**：方向性选择风险最大；不能保证黄金转涨后成立；没有 old/new/跨周期。
- n=55 / val=13；val 正 +4.1R 但小；月度混合；filters 含 post-hoc 成分（audit 发现后加）。
- fee 19.5R vs gross 33.4R；净 edge 薄（avg +0.253R）；signal fill 仅 42.4%（busy 76）。
- XAUT 只有 12,161 obs；无法像 BTC 做 720d；`data_xaut_1h4h` 研究未采用。
- 无 trailing/partial；**research candidate v1**，不是 live/forward 承诺；需要 forward/更大样本/跨周期验证。

## 5. 命名/落盘

- strategy_id `ema_trend`（同族；macro signal + short + filters 通过 params 表达）；release `ema_macro_trend_xaut_v1`；main binding XAUTUSDT；`read_mode:none`；`exit_overlay:none`。
- 下一步若要 finalize XAUT：先 forward/paper；保留这次 research audit；不要因为 55 笔/9 个月就实盘。

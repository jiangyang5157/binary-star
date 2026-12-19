> **Historical 30m research (2026-12-20):** results below are the 30m baseline from old `data/`; canonical is now 15m (`data_15m/`, `15m_1h_m15`). Not current 15m validation.

# Step4-XAUT candidate v1 — `ema_macro_trend_xaut_v1`

> 状态：**Step4-XAUT research candidate v1（2026-12-19）**；不绑定前向验证/实盘承诺。
> 主线 binding：`XAUTUSDT → strategy: ema_trend, release: ema_macro_trend_xaut_v1, read_mode: none`；`exit_overlay` 默认 none。
> 数据：canonical `data/XAUTUSDT` 12,161 obs，2026-04-09→2026-12-18（**-23.3%** 下行期；无 old/new，只有 dev/val）；**short-only**，有方向性选择风险。

## 规则

- **macro (1h) EMA 8/21 金叉/死叉**，`cross_max_age: 1`（只取交叉后最早一档）；`signal_timeframe: macro`。
- **short-only**（只做 macro 死叉）；`require_macro_alignment: false`，`require_trend_ema: true`（macro close < EMA55）。
- **macro ADX ≤ 28**（`min_adx 0`, `max_adx 28`）；**排除 micro vol_state=extreme**；**排除 micro squeeze 状态**。
- ATR stop **2.0×macro ATR**；TP **2R**；market next-open；固定 SL/TP；无 trailing/partial；`read_mode: none`（Step3 不用）；0 LLM。
- 参数在 `config/strategies/ema_macro_trend_xaut_v1.yaml`；主配置在 `config/strategy_decision.yaml`；历史研究在 `research/step4/`。

## 数据与结果（canonical XAUT；audit 口径）

| split | n | win | **net R** | gross R | fee R | avg R | avgWin/avgLoss | payoff | PF | worst | maxDD | TP/SL |
|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---|
| **full** | 55 | 54.5% | **+13.917** | +33.438 | 19.521 | +0.253 | 1.60 / −1.36 | 1.17 | **1.41** | −1.94 | −6.86 | 30/25 |
| dev（ts<2026-10-16） | 42 | 54.8% | **+9.801** | +25.432 | 15.631 | +0.233 | 1.55 / −1.36 | 1.14 | 1.38 | −1.94 | −6.86 | 23/19 |
| val（≥2026-10-16） | 13 | 53.8% | **+4.116** | +8.006 | 3.890 | +0.317 | 1.76 / −1.37 | 1.29 | 1.50 | −1.76 | −3.21 | 7/6 |

- Funnel：enter 132 / busy 76 / active 56 / filled 56 / timeout 0 / fill **100%** / signal fill **42.4%**；avg wait 1.00。
- Audit：`research/step4/reports/xaut-audit-final-{full,dev,val}.md`；funnel/逐笔/无未来/R-fee 复算全部 ✅（含一笔 market 入场 gap through stop：真实记 −1.94R，未隐藏）。
- 月度很混合：2026-04 +6.86、05 −0.39、06 −0.39、07 −3.79、08 +2.97、09 +4.59、10 +0.22、11 +4.34、12 −0.49；前半 +3.51 / 后半 +10.40（n27/28）→ 正收益不是每月稳定，**更靠后半段**。
- 邻域（都 dev/val 正）：max_adx 30 → +11.195（n59）；max_adx 32 → +12.530（n60）；exclude extreme+expanding → +11.483（n50）；age2 → +9.303（n69）；原始无 filter baseline +2.968（n70，dev +2.889 / val +0.079）→ 风险 filter 是收益主要来源。
- 之前失败：15m micro EMA 全系（short-only 仍约 −1.1R；long-only −12.4R；both −55R）；1h_4h micro 1h/4h 也多为负；squeeze/vp 全负；macro 1h 信号 + short-only 才出现正的；filters 去掉 extreme/squeeze/ADX30+ 的尾部。

## 限制（必须说）

- **short-only + 仅 9 个月下行期**：这是最大的风险；不是跨周期验证的策略。若黄金转涨，方向可能失效。
- n=55 / val=13；月度混合；filters 是 audit 后的风险过滤（有 post-hoc 成分）；无 old/new、无 forward。
- XAUT 只有 12,161 obs（2026-03-26 上市后全部可用）；不能像 BTC 做 720d old/new。
- 成本占比高：gross +33.4R / fee 19.5R；净 edge 薄（avg +0.253R）；fill signal 42.4%（busy 严重）。
- 无 trailing/partial；**research candidate v1，不是 live 承诺**；Step3 保留但不用。

## 研究路径（可复现）

- `research/step4/reports/xaut-screen-*.md`：EMA 15m/1h_4h 基线；
- `xaut-round1-side`：short-only vs long-only；
- `xaut-round2-macro-signal` / `round3-macro-age`：macro 1h 信号、age1 出现正 baseline；
- `xaut-round4-macro-age1` / `round5-macro-filters` / `round6-filters2`：ATR/ADX/target 邻域 & 风险 filters；
- `xaut-audit-ma1-maxadx28-*`、`xaut-audit-final-*`：审计；
- 1h_4h 数据在 `data_xaut_1h4h/`（独立研究根；未绑定）；报告 `xaut-1h4h-*`。

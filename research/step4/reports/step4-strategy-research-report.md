# Step4 策略研究阶段报告（2026-12-19；0 LLM）

> Step1/2/3 契约冻结；新根 `data/` (180d) + 扩展根 `data_360/`（360d BTC / ~9mo XAUT；0 LLM archive + Step2）。固定 SL/TP、无 trailing/partial、read_mode=none；移动止损留作未来；全部 0 LLM。
> 评估：**win rate 只是诊断**；主指标 net R/expectancy、payoff、PF、worst、maxConsecLoss、maxDD、TP/SL；fillability 独立。详见 `step4-research-plan.md`、`step4-audit-tooling.md`。

## 1. 数据

- `data/`（180d，BTC+XAUT，15m_1h）：17,434 obs；dev 5,664 / val 3,053（split ts<1792108800000）。
- **`data_360/`（扩展；0 LLM）**：Vision archive 360d + REST 近 30d；Step2：**BTC 17,373 obs（2025-12→2026-12）**、**XAUT 12,161 obs（2026-04→2026-12；XAUT archive 只到 2026-03-26 起）**；dev 14,304 / val 3,069（BTC）、9,092 / 3,069（XAUT）；1.9GB。
  - data audit（`step4-data-audit-360.md`）：bad_json=0；策略字段全非空；taker/top LS 仅近段 1,411 obs；早期 BTC cross_asset 缺 peer（5,212 warnings）；regime 分布覆盖 trend_up/trend_down/range；donchian breakouts 1,613。
  - `data/` 保留；旧根 `backtest/` 已删；Step3 v1.2 未用于本次（read_mode=none）。

## 2. 策略结果总览

| 策略 | 数据 | 最佳状态（full） | 结论 |
|---|---|---|---|
| `vp_regime` | 180d | BTC 25 closed net −5.26R / XAUT 54 closed −34.76R（wide1.5+ADX22） | 停止；两轮无正 |
| `vp_regime` | 360d | BTC 58 closed −18.33R / XAUT 76 −42.24R | 更差，停止 |
| `ema_trend` | 180d | BTC 36 closed net −6.95R（ADX22/ATR2.0）；XAUT 25 −10.54R | 无正；停止 |
| `ema_trend` | 360d | **`ema_adx28_atr2p5_age2`：BTC +1.006R（21 closed）/ XAUT +0.679R（10 closed）** | **唯一双 symbol net 正候选，但薄/脆弱** |
| `squeeze_breakout` | 180d | BTC −35.2R（bp10）；360d baseline BTC −109.2R / XAUT −4.15R | 停止；无正 |

## 3. 360d 正候选：`ema_adx28_atr2p5_age2`

规则：micro EMA 8/21（age≤2 新鲜金叉/死叉）+ macro alignment 同向 + price 在 EMA55 同侧；ADX≥28；ATR 2.5 stop；2R target；market next-open；固定 SL/TP；无 trailing；无 read。

| symbol | n | win（诊断） | **net R** | gross R | fee R | avg R | avgWin / avgLoss | payoff | PF | worst | maxDD | TP/SL |
|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---|
| BTCUSDT | 21 | 42.9% | **+1.006** | +5.701 | 4.695 | +0.048 | +1.71 / −1.20 | 1.43 | 1.07 | −1.50 | −5.21 | 9/12 |
| XAUTUSDT | 10 | 50.0% | **+0.679** | +4.593 | 3.915 | +0.068 | +1.56 / −1.43 | 1.10 | 1.10 | −1.49 | −4.08 | 5/5 |

- Funnel：BTC enter 22 / busy 1 / active 21 / filled 21 / timeout 0 / fill 100% / signal fill 95.5%；XAUT 11/1/10/10/0/100%/90.9%。
- Audit（`step4-audit360-ema-age2.md`）：BTC/XAUT **全部 funnel/逐笔/未来函数检查 ✅**（无重叠、无未来 fill、价格/R/fee 一致）。
- **但脆弱性明显**：
  - dev/val：BTC dev n=18 **+1.388**，val n=3 **−0.382**；XAUT dev n=6 **+0.572**，val n=4 **+0.107**；正收益主要来自旧 dev，val 极小。
  - BTC 分组：long 12 **+5.538** vs short 9 −4.532；trend_up +5.538 vs trend_down −4.532；ADX 25–30 +5.256 vs 30+ −4.250；**靠 long/trend_up/ADX25-30**。
  - 邻域（`step4-research360-ema-robust.md`）：age1 BTC −5.19 / XAUT +3.10；age3 BTC +1.33 / XAUT −0.72；ADX27 BTC +1.51 / XAUT −3.39；ADX29 双负；ATR2.25 BTC −8.43 / XAUT +1.55；ATR2.75 BTC +1.45 / XAUT −3.50。**双 symbol 正只在所选格附近；BTC 在 age2/3、ADX27、ATR2.75 为正** → BTC 正收益有邻域一致性，XAUT 是 knife-edge。
- **结论：达到了“至少一个 symbol（BTC）在 360d 上 net 正”的候选；但 n 小、val 薄、双 symbol 不稳健；不能称为已验证的可交易正收益策略，只能算“值得继续验证的候选”。**

## 4. 与 web 参考/经典策略的对应（hypothesis 来源，不当作证据）

- 参考来源（外部，仅作假设）：[时间序列动量/EMA+ATR 类研究](https://dl.acm.org/doi/full/10.1145/3788763.3788797#1)、[Donchian 通道突破研究](https://jwmfp.mfpc.org.my/wp-content/uploads/2025/09/4-Paper-Old-Bands-New-Signals.pdf#1)、[Gate 布林带 squeeze/均值回归研究](https://www.gate.com/pt-br/research/article/gate-research-bollinger-bands-in-crypto-markets-effectiveness-analysis-and-mean-reversion-strategy-backtest#1)、[时序 CTA 退出机制综述](http://stockfinance.sina.cn/stock/go.php/paper/reportid/834426337942/index.phtml?vt=4&autocallup=no&isfromsina=no#1)。
- 与我们的结果一致：趋势/动量类（EMA、Donchian）在**单边趋势**中有效、震荡中差；成本/反转/假突破是主要敌人；squeeze 突破在 180/360d 上都未转正；EMA+ADX+宽 ATR 止损的 BTC 结果最接近/略正。
- 注意：网上“数万次参数扫描验证”的结果有严重多重检验/数据挖掘风险（例如某 TradingView 帖子自述 688,500 配置搜索），我们只借**机制**，不借结论。
- 关于两类 payoff 画像：我们测过 target3R（低胜率/高 payoff）在 180d 未转正；高胜率/宽止损/早 TP 也尚未系统测（下一步可做，但当前固定 SL/TP、不做 trailing）。当前候选是中等胜率（43–50%）、payoff 1.1–1.4、PF 1.1，**不是极端画像**。

## 5. 下一步 / 建议

1. **候选（BTC，ema_adx28_atr2p5_age2）先做 forward/更多数据验证**，不要把 360d 结果当定论；至少需要更多独立月份（>360d）或 walk-forward；可考虑 Step2 加特征（20/80 MA/其他因子）但要重新 Step2、0 LLM。
2. **不要做无边界网格**；邻域已看到很多格单 symbol 负；后续只在预注册假设上测试（如 BTC long/trend_up 过滤、ATR/ADX 邻域）；
3. 固定 SL/TP、无 trailing 保持；read 不参与；0 LLM；
4. 若 owner 接受：可把 **BTC-only `ema_adx28_atr2p5_age2`** 作为“候选/研究版”记录（带 val 小、n 小、knife-edge 声明），不直接上实盘/不宣称稳健 edge。

## 6. 720d BTC 独立验证 & 最终候选（2026-12-19 更新）

- `data_720/`：BTC-only 34,654 obs（2024-12→2026-12）；data audit 全字段非空、bad_json 0。
- **old/new**：old = 2025-12-22 之前（独立更早 360d）；new = 原 360d 段。
- 最终 best：**`ema_adx28_30_atr2p5`（BTC）** — EMA 8/21（age≤4）+ macro alignment + price>EMA55；**ADX 28–30（上下限）**；ATR 2.5 stop；2R target；market next-open；fixed SL/TP；无 trailing/read。

| split | n | win | **net R** | gross R | fee R | avg R | avgWin/avgLoss | payoff | PF | worst | maxDD | TP/SL |
|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---|
| **720d full** | 30 | 63.3% | **+19.629** | +26.440 | 6.810 | +0.654 | 1.71 / −1.16 | 1.47 | 2.53 | −1.34 | −2.49 | 19/11 |
| old（<2025-12-22） | 16 | 68.8% | +13.248 | +16.744 | 3.496 | +0.828 | 1.74 / −1.17 | 1.48 | 3.26 | −1.34 | −2.44 | 11/5 |
| new（≥2025-12-22） | 14 | 57.1% | +6.381 | +9.695 | 3.315 | +0.456 | 1.66 / −1.16 | 1.44 | 1.92 | −1.30 | −2.49 | 8/6 |
| dev | 28 | 64.3% | +19.147 | +25.485 | 6.338 | +0.684 | 1.71 / −1.17 | 1.47 | 2.64 | −1.34 | −2.49 | 18/10 |
| val | 2 | 50.0% | +0.482 | +0.955 | 0.473 | +0.241 | 1.59 / −1.11 | 1.44 | 1.44 | −1.11 | −1.11 | 1/1 |

- Funnel：enter 34 / busy 4 / active 30 / filled 30 / timeout 0 / fill 100% / signal fill 88.2%；audit 全部 integrity ✅。
- Side：long 16 **+15.465R** PF 4.20 / short 14 **+4.165R** PF 1.52；regime：trend_up +15.465 / trend_down +4.165。**两侧/两 regime 都正**。
- 邻域：ADX cap30 +19.629 / cap31 +21.186 / cap32 +14.014；age2+cap30 +13.273 / age3+cap30 +20.306；old/new 均正。**BTC 参数邻域稳健**。
- **XAUT 不稳健**：360d cap30 −4.900（age2 cap30 +1.818，age3 −0.950）；最终候选定位 **BTC-only**。
- 早期候选 `ema_adx28_atr2p5_age2`（无 cap）：720d BTC +2.414R（old +1.408/new +1.006），360d 双 symbol +1.006/+0.679；作为历史；cap30 版本是最终 best。
- 限制：30 trades / val 2；数据仅 2 年 BTC；成本、执行（market next-open、单仓位、无资金费/滑点除 SL buffer）；无 trailing；不构成实盘承诺。下一步建议：forward/延长数据验证、参数邻域已大致健康；可把该候选作为研究版；不要因 30 笔就上实盘。

## 7. 工程收口（2026-12-19）

- 最终命名：`ema_adx_band` / release `ema_adx_band_btc_v1`；BTC-only。
- 主线 `config/strategy_decision.yaml` 改为 symbol binding；`read_mode` 属 symbol binding；BTC `read_mode:none`（Step3 保留可选、不调用）；XAUT 未绑定 fail-closed；release `read_support:[none]`，required 校验拒绝。
- 研究历史全部归档 `research/step4/`（configs/reports/base；未删）；最终摘要 `docs/notes/step4-btc-v1.md`；主线短版见该文件。
- Trailing 未进 v1；留 v1.1 overlay 预注册 A/B。

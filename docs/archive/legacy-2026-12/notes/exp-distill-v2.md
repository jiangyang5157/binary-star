# 蒸馏 v2 原型：VP 支撑/阻力区 + derived 序列 + flow/micro（侧车数据，0-LLM）

> 2026-12-17 · `scripts/distill_v2_probe.py`。**不改 legacy feature/key**；侧车 `distill_v2`；原始数据全部来自现有 history/derived；每 dataset 存 `/tmp/distill_v2/<key>.jsonl.gz`。

## btc_29d（backtest / BTCUSDT；ts=1409）

- 平均 zones/ts=19.9；nearest support/resistance 覆盖=72%/100%；derived last 覆盖 OI/LS/funding=1409/1409/1409；liquidations available=False
- flow 字段覆盖：cvd_8=100%，large_trade_z=100%，wick=100%，rv24=100%

## VP 支撑/阻力区事件研究（0-LLM，描述性）

> 每个 ts 取最近的支撑/阻力区（现价到区边界距离 ≤1.0×macro ATR；micro 区用 micro ATR）；统计随后 4h/24h 内：是否跌破区间低点/突破区间高点、方向收益。分组：current/prior（macro 当前/前窗）、micro；强度、触碰次数。**仅描述，不是策略回测**。

| 组 | n | 守住区边界% | 方向为正% | 方向平均收益% |
|---|---:|---:|---:|---:|
| resistance|ALL|4h | 404 | 28.2% | 53.2% | +0.031% |
| resistance|macro_current|4h | 167 | 40.1% | 52.7% | +0.018% |
| resistance|micro_current|4h | 237 | 19.8% | 53.6% | +0.041% |
| resistance|ALL|24h | 404 | 13.1% | 58.9% | +1.074% |
| resistance|macro_current|24h | 167 | 16.2% | 52.1% | +1.103% |
| resistance|micro_current|24h | 237 | 11.0% | 63.7% | +1.054% |
| support|ALL|4h | 286 | 29.7% | 43.7% | -0.307% |
| support|macro_current|4h | 99 | 43.4% | 50.5% | -0.231% |
| support|micro_current|4h | 187 | 22.5% | 40.1% | -0.348% |
| support|ALL|24h | 286 | 10.1% | 32.2% | -1.372% |
| support|macro_current|24h | 99 | 15.2% | 36.4% | -0.742% |
| support|micro_current|24h | 187 | 7.5% | 29.9% | -1.706% |

- 基准（全部 ts 的 4h 平均收益）：-0.205%（n=1408）；正收益占比 45.0%

- 基准（全部 ts 的 24h 平均收益）：-1.199%（n=1408）；正收益占比 40.1%

**btc_29d：连续变量与未来收益/Abs 收益的 Pearson 相关（n≥30；仅描述，非扣费收益）**

| 变量 | h | n | r(ret) | r(|ret|) |
|---|---:|---:|---:|---:|
| oi_delta24 | 4h | 1362 | -0.126 | +0.195 |
| oi_delta24 | 24h | 1362 | -0.394 | +0.292 |
| oi_delta4 | 4h | 1402 | -0.092 | +0.193 |
| oi_delta4 | 24h | 1402 | -0.117 | +0.142 |
| ls_last | 4h | 1408 | -0.185 | +0.316 |
| ls_last | 24h | 1408 | -0.303 | +0.419 |
| funding_last | 4h | 1408 | -0.024 | -0.068 |
| funding_last | 24h | 1408 | -0.130 | +0.039 |
| cvd8 | 4h | 1408 | +0.109 | -0.054 |
| cvd8 | 24h | 1408 | +0.063 | -0.084 |
| large_trade_z | 24h | 1408 | +0.008 | -0.042 |
| rv24 | 4h | 1408 | -0.047 | +0.274 |
| rv24 | 24h | 1408 | -0.120 | +0.350 |
| range_pos | 4h | 1408 | -0.018 | -0.068 |
| range_pos | 24h | 1408 | +0.097 | -0.152 |
| rsi | 4h | 1408 | +0.026 | -0.131 |
| rsi | 24h | 1408 | +0.064 | -0.128 |

## xaut_29d（backtest / XAUTUSDT；ts=1409）

- 平均 zones/ts=20.3；nearest support/resistance 覆盖=88%/100%；derived last 覆盖 OI/LS/funding=1409/1409/1409；liquidations available=False
- flow 字段覆盖：cvd_8=100%，large_trade_z=100%，wick=100%，rv24=100%

## VP 支撑/阻力区事件研究（0-LLM，描述性）

> 每个 ts 取最近的支撑/阻力区（现价到区边界距离 ≤1.0×macro ATR；micro 区用 micro ATR）；统计随后 4h/24h 内：是否跌破区间低点/突破区间高点、方向收益。分组：current/prior（macro 当前/前窗）、micro；强度、触碰次数。**仅描述，不是策略回测**。

| 组 | n | 守住区边界% | 方向为正% | 方向平均收益% |
|---|---:|---:|---:|---:|
| resistance|ALL|4h | 271 | 24.7% | 49.4% | +0.022% |
| resistance|macro_current|4h | 36 | 19.4% | 33.3% | -0.172% |
| resistance|macro_prior|4h | 14 | 50.0% | 64.3% | +0.255% |
| resistance|micro_current|4h | 221 | 24.0% | 51.1% | +0.039% |
| resistance|ALL|24h | 271 | 9.6% | 43.2% | +0.041% |
| resistance|macro_current|24h | 36 | 8.3% | 30.6% | -0.304% |
| resistance|macro_prior|24h | 14 | 21.4% | 57.1% | +0.460% |
| resistance|micro_current|24h | 221 | 9.0% | 44.3% | +0.071% |
| support|ALL|4h | 316 | 29.4% | 49.7% | +0.022% |
| support|macro_current|4h | 46 | 47.8% | 67.4% | +0.197% |
| support|macro_prior|4h | 32 | 40.6% | 62.5% | +0.041% |
| support|micro_current|4h | 238 | 24.4% | 44.5% | -0.014% |
| support|ALL|24h | 316 | 13.0% | 50.6% | -0.305% |
| support|macro_current|24h | 46 | 10.9% | 73.9% | +0.889% |
| support|macro_prior|24h | 32 | 28.1% | 65.6% | +0.035% |
| support|micro_current|24h | 238 | 11.3% | 44.1% | -0.581% |

- 基准（全部 ts 的 4h 平均收益）：-0.024%（n=1409）；正收益占比 49.0%

- 基准（全部 ts 的 24h 平均收益）：-0.135%（n=1409）；正收益占比 50.6%

**xaut_29d：连续变量与未来收益/Abs 收益的 Pearson 相关（n≥30；仅描述，非扣费收益）**

| 变量 | h | n | r(ret) | r(|ret|) |
|---|---:|---:|---:|---:|
| oi_delta24 | 4h | 1363 | -0.119 | +0.087 |
| oi_delta24 | 24h | 1363 | -0.093 | +0.084 |
| oi_delta4 | 24h | 1403 | -0.137 | +0.083 |
| ls_last | 4h | 1409 | -0.095 | -0.008 |
| ls_last | 24h | 1409 | -0.269 | +0.166 |
| funding_last | 4h | 1409 | -0.120 | -0.010 |
| funding_last | 24h | 1409 | +0.045 | -0.071 |
| cvd8 | 24h | 1409 | +0.074 | -0.025 |
| large_trade_z | 24h | 1409 | -0.020 | +0.058 |
| wick_skew | 24h | 1409 | -0.045 | +0.000 |
| rv24 | 4h | 1409 | +0.023 | +0.323 |
| rv24 | 24h | 1409 | -0.139 | +0.228 |
| range_pos | 4h | 1409 | -0.003 | -0.099 |
| range_pos | 24h | 1409 | -0.066 | -0.166 |
| rsi | 4h | 1409 | +0.008 | -0.131 |
| rsi | 24h | 1409 | -0.049 | -0.200 |

## btc_60d（/tmp/bs_shadow / BTCUSDT；ts=2881）

- 平均 zones/ts=19.1；nearest support/resistance 覆盖=68%/100%；derived last 覆盖 OI/LS/funding=2881/2881/2881；liquidations available=False
- flow 字段覆盖：cvd_8=100%，large_trade_z=100%，wick=100%，rv24=100%

## VP 支撑/阻力区事件研究（0-LLM，描述性）

> 每个 ts 取最近的支撑/阻力区（现价到区边界距离 ≤1.0×macro ATR；micro 区用 micro ATR）；统计随后 4h/24h 内：是否跌破区间低点/突破区间高点、方向收益。分组：current/prior（macro 当前/前窗）、micro；强度、触碰次数。**仅描述，不是策略回测**。

| 组 | n | 守住区边界% | 方向为正% | 方向平均收益% |
|---|---:|---:|---:|---:|
| resistance|ALL|4h | 876 | 31.6% | 53.5% | +0.067% |
| resistance|macro_current|4h | 338 | 38.2% | 51.8% | +0.034% |
| resistance|macro_prior|4h | 57 | 68.4% | 71.9% | +0.327% |
| resistance|micro_current|4h | 481 | 22.7% | 52.6% | +0.060% |
| resistance|ALL|24h | 876 | 15.3% | 61.0% | +0.836% |
| resistance|macro_current|24h | 338 | 18.9% | 56.2% | +0.697% |
| resistance|macro_prior|24h | 57 | 40.4% | 94.7% | +1.742% |
| resistance|micro_current|24h | 481 | 9.8% | 60.3% | +0.826% |
| support|ALL|4h | 630 | 24.1% | 42.9% | -0.233% |
| support|macro_current|4h | 186 | 27.4% | 39.2% | -0.323% |
| support|macro_prior|4h | 34 | 17.6% | 38.2% | -0.103% |
| support|micro_current|4h | 410 | 23.2% | 44.9% | -0.203% |
| support|ALL|24h | 630 | 8.4% | 33.7% | -1.110% |
| support|macro_current|24h | 186 | 8.6% | 33.9% | -0.888% |
| support|macro_prior|24h | 34 | 0.0% | 0.0% | -2.152% |
| support|micro_current|24h | 410 | 9.0% | 36.3% | -1.125% |

- 基准（全部 ts 的 4h 平均收益）：-0.164%（n=2880）；正收益占比 45.0%

- 基准（全部 ts 的 24h 平均收益）：-0.962%（n=2880）；正收益占比 39.8%

**btc_60d：连续变量与未来收益/Abs 收益的 Pearson 相关（n≥30；仅描述，非扣费收益）**

| 变量 | h | n | r(ret) | r(|ret|) |
|---|---:|---:|---:|---:|
| oi_delta24 | 4h | 2834 | -0.060 | +0.146 |
| oi_delta24 | 24h | 2834 | -0.249 | +0.210 |
| oi_delta4 | 4h | 2874 | -0.037 | +0.140 |
| oi_delta4 | 24h | 2874 | -0.052 | +0.076 |
| ls_last | 4h | 2880 | -0.125 | +0.263 |
| ls_last | 24h | 2880 | -0.213 | +0.319 |
| funding_last | 4h | 2880 | +0.003 | -0.168 |
| funding_last | 24h | 2880 | -0.007 | -0.117 |
| cvd8 | 4h | 2880 | +0.071 | -0.061 |
| cvd8 | 24h | 2880 | +0.038 | -0.047 |
| rv24 | 4h | 2880 | -0.050 | +0.348 |
| rv24 | 24h | 2880 | -0.135 | +0.406 |
| range_pos | 4h | 2880 | -0.015 | -0.089 |
| range_pos | 24h | 2880 | +0.069 | -0.122 |
| rsi | 4h | 2880 | +0.013 | -0.125 |
| rsi | 24h | 2880 | +0.038 | -0.075 |

## btc_180d（/tmp/bs_1h_4h_legacy / BTCUSDT；ts=1089）

- 平均 zones/ts=17.2；nearest support/resistance 覆盖=85%/91%；derived last 覆盖 OI/LS/funding=1089/1089/1089；liquidations available=False
- flow 字段覆盖：cvd_8=100%，large_trade_z=100%，wick=100%，rv24=100%

## VP 支撑/阻力区事件研究（0-LLM，描述性）

> 每个 ts 取最近的支撑/阻力区（现价到区边界距离 ≤1.0×macro ATR；micro 区用 micro ATR）；统计随后 4h/24h 内：是否跌破区间低点/突破区间高点、方向收益。分组：current/prior（macro 当前/前窗）、micro；强度、触碰次数。**仅描述，不是策略回测**。

| 组 | n | 守住区边界% | 方向为正% | 方向平均收益% |
|---|---:|---:|---:|---:|
| resistance|ALL|4h | 361 | 61.8% | 51.0% | +0.028% |
| resistance|macro_current|4h | 151 | 72.8% | 55.6% | +0.071% |
| resistance|macro_prior|4h | 38 | 71.1% | 42.1% | -0.044% |
| resistance|micro_current|4h | 172 | 50.0% | 48.8% | +0.007% |
| resistance|ALL|24h | 361 | 27.1% | 43.8% | +0.052% |
| resistance|macro_current|24h | 151 | 31.8% | 41.7% | -0.201% |
| resistance|macro_prior|24h | 38 | 26.3% | 34.2% | -0.123% |
| resistance|micro_current|24h | 172 | 23.3% | 47.7% | +0.313% |
| support|ALL|4h | 272 | 51.5% | 49.3% | -0.104% |
| support|macro_current|4h | 80 | 67.5% | 60.0% | -0.015% |
| support|macro_prior|4h | 36 | 58.3% | 47.2% | -0.149% |
| support|micro_current|4h | 156 | 41.7% | 44.2% | -0.138% |
| support|ALL|24h | 272 | 22.4% | 49.3% | -0.204% |
| support|macro_current|24h | 80 | 41.2% | 60.0% | +0.239% |
| support|macro_prior|24h | 36 | 25.0% | 36.1% | -0.435% |
| support|micro_current|24h | 156 | 12.2% | 46.8% | -0.379% |

- 基准（全部 ts 的 4h 平均收益）：-0.021%（n=1088）；正收益占比 50.9%

- 基准（全部 ts 的 24h 平均收益）：-0.124%（n=1088）；正收益占比 49.8%

**btc_180d：连续变量与未来收益/Abs 收益的 Pearson 相关（n≥30；仅描述，非扣费收益）**

| 变量 | h | n | r(ret) | r(|ret|) |
|---|---:|---:|---:|---:|
| oi_delta24 | 4h | 1088 | -0.017 | +0.077 |
| oi_delta24 | 24h | 1088 | -0.103 | +0.170 |
| oi_delta4 | 4h | 1088 | -0.013 | +0.106 |
| oi_delta4 | 24h | 1088 | -0.014 | +0.061 |
| ls_last | 4h | 1088 | -0.099 | +0.242 |
| ls_last | 24h | 1088 | -0.221 | +0.282 |
| funding_last | 4h | 1088 | +0.025 | -0.048 |
| funding_last | 24h | 1088 | +0.070 | -0.014 |
| cvd8 | 24h | 1088 | +0.044 | +0.049 |
| large_trade_z | 4h | 1088 | +0.004 | +0.047 |
| wick_skew | 24h | 1088 | +0.060 | -0.093 |
| rv24 | 4h | 1088 | -0.013 | +0.357 |
| rv24 | 24h | 1088 | -0.072 | +0.383 |
| range_pos | 4h | 1088 | +0.046 | -0.074 |
| range_pos | 24h | 1088 | +0.062 | -0.048 |
| rsi | 4h | 1088 | +0.027 | -0.079 |
| rsi | 24h | 1088 | +0.050 | +0.008 |

## xaut_180d（/tmp/bs_xaut_1h_4h / XAUTUSDT；ts=1089）

- 平均 zones/ts=18.5；nearest support/resistance 覆盖=86%/94%；derived last 覆盖 OI/LS/funding=1089/1089/1089；liquidations available=False
- flow 字段覆盖：cvd_8=100%，large_trade_z=100%，wick=100%，rv24=100%

## VP 支撑/阻力区事件研究（0-LLM，描述性）

> 每个 ts 取最近的支撑/阻力区（现价到区边界距离 ≤1.0×macro ATR；micro 区用 micro ATR）；统计随后 4h/24h 内：是否跌破区间低点/突破区间高点、方向收益。分组：current/prior（macro 当前/前窗）、micro；强度、触碰次数。**仅描述，不是策略回测**。

| 组 | n | 守住区边界% | 方向为正% | 方向平均收益% |
|---|---:|---:|---:|---:|
| resistance|ALL|4h | 302 | 59.6% | 56.0% | +0.033% |
| resistance|macro_current|4h | 115 | 77.4% | 63.5% | +0.080% |
| resistance|macro_prior|4h | 19 | 63.2% | 36.8% | -0.093% |
| resistance|micro_current|4h | 168 | 47.0% | 53.0% | +0.015% |
| resistance|ALL|24h | 302 | 35.1% | 58.3% | +0.158% |
| resistance|macro_current|24h | 115 | 59.1% | 75.7% | +0.435% |
| resistance|macro_prior|24h | 19 | 21.1% | 36.8% | -0.223% |
| resistance|micro_current|24h | 168 | 20.2% | 48.8% | +0.011% |
| support|ALL|4h | 306 | 62.1% | 52.0% | +0.010% |
| support|macro_current|4h | 130 | 80.8% | 57.7% | -0.001% |
| support|macro_prior|4h | 8 | 75.0% | 62.5% | +0.163% |
| support|micro_current|4h | 168 | 47.0% | 47.0% | +0.012% |
| support|ALL|24h | 306 | 31.4% | 43.5% | -0.086% |
| support|macro_current|24h | 130 | 46.9% | 45.4% | -0.173% |
| support|macro_prior|24h | 8 | 37.5% | 37.5% | +0.556% |
| support|micro_current|24h | 168 | 19.0% | 42.3% | -0.048% |

- 基准（全部 ts 的 4h 平均收益）：-0.009%（n=1088）；正收益占比 49.8%

- 基准（全部 ts 的 24h 平均收益）：-0.053%（n=1088）；正收益占比 47.6%

**xaut_180d：连续变量与未来收益/Abs 收益的 Pearson 相关（n≥30；仅描述，非扣费收益）**

| 变量 | h | n | r(ret) | r(|ret|) |
|---|---:|---:|---:|---:|
| ls_last | 4h | 1088 | -0.009 | +0.061 |
| ls_last | 24h | 1088 | -0.031 | +0.078 |
| cvd8 | 24h | 1088 | +0.077 | +0.054 |
| large_trade_z | 4h | 1088 | +0.004 | +0.150 |
| large_trade_z | 24h | 1088 | -0.005 | +0.122 |
| rv24 | 4h | 1088 | -0.003 | +0.263 |
| rv24 | 24h | 1088 | +0.037 | +0.191 |
| range_pos | 4h | 1088 | -0.007 | -0.041 |

## 结论与下一步（2026-12-17）

- **已收集**：5 数据集（BTC/XAUT 29d、BTC 60d、BTC/XAUT 180d；~7.9k ts）侧车蒸馏 v2：VP 支撑/阻力区（当前 macro + 前一滚动窗口 macro + micro 节点；含宽度/强度/触碰/守住-突破/角色）、nearest S/R、VP 演化、OI/LS/funding 序列统计、taker/CVD、大单、影线、realized vol、range 位置等；数据在 `/tmp/distill_v2/*.jsonl.gz`，样本在 `evidence/distill-v2-sample-*.json`；未改 legacy key/feature/read/strategy。
- **VP 区**：180d 有“触碰/守住/突破”结构但不自带方向 edge（resistance 守 61.8%@4h、support 51.5%@4h；24h 27%/22%；方向收益≈0）；29d/60d 的“support 做多亏、resistance 做空赚”是下跌市偏空 beta；prior 窗口 zone 样本小且 180d 不成立 → 不作独立信号，适合做 LLM 语境/候选锚点/目标池。
- **derived/flow**：LS 与未来收益负相关、与未来 |收益| 正相关；OI delta24 与未来收益负相关（regime 依赖）、与 |收益| 正相关；rv24 与 |收益| 强正相关（波动聚集）；cvd8 弱正；large_trade/funding/wick 不稳定 → 对风险/波动/regime 有价值，对方向弱。
- **LLM/order 门槛**：按用户原则——LLM 进不进看测试/策略；下一步先深化 zone/derived 的 0-LLM 诊断（分组/对照/OOS），再决定字段进 feature/LLM observation 与候选几何；LLM raw 可观测性修复（raw/usage/reasoning/observation 落盘、失败不缓存）在重新启用 LLM 前完成。详见 `design-distill-v2.md`。

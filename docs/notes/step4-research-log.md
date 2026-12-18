# Step4 策略研究 log（2026-12-19；Step1/2/3 冻结；0 LLM）

> 计划：`step4-research-plan.md`；runner：`scripts/step4_research.py`；数据：`data/`（180d, BTC+XAUT, 15m_1h, 17,434 obs）；read_mode=none。
> 预注册 split：**dev** ts<1792108800000（2026-10-16 00:00 UTC，~118d）；**val** ts≥1792108800000（~64d）。两 symbol 都报告。
> 固定 SL/TP（**无 trailing/partial**；移动止损留作未来）；费用=2×taker（0.001/边）；sl buffer 按 symbol；SL-first；单 symbol 一次 1 个 pending/open。
> 诚实声明：本轮报告同时列 dev/val 作 monitoring，**val 不是严格盲测**；选择以 dev + 两 symbol 一致性为主；任何结论都是 exploratory，不是 OOS 认证。

## Run 0 — vp_regime baseline（新根）

文件：`step4-research-vp-regime-baseline.md/.json`；variant `vp_regime_base`；strategy_hash `4600a8da95b7`。
核心（full）：

| symbol | closed | win | net R | gross R | fee R | avgWin / avgLoss | maxDD | TP/SL |
|---|---:|---:|---:|---:|---:|---|---:|---|
| BTCUSDT | 141 | 28.4% | -100.808 | -14.584 | 86.224 | 1.57 / -1.62 | -102.2 | 40/101 |
| XAUTUSDT | 109 | 17.4% | -131.259 | -28.589 | 102.670 | 2.42 / -1.97 | -131.3 | 19/90 |

- 旧根 baseline（40 closed / net −31.7R）在新根上复现为更大规模负值；**gross 与 net 都负**；fee 是主要拖累（BTC 0.61R/trade、XAUT 0.94R/trade）。
- range branch：BTC 6 closed / 0% win / net −11.6R；XAUT 8 closed / 0% win / net −20.4R → 明确拖累。
- trend branch：BTC 135 closed / 29.6% / net −89.2R；XAUT 101 / 18.8% / −110.9R。
- hold 主因：risk_gate（2900/2854）、rr_net_failed（2426/2457）、no_trigger、regime_ambiguous 1282/1186、entry_distance；说明成本/RR 门与触发都严；但先看结构。

## Round 1 — 预注册结构假设（5 变体）

文件：`step4-research-vp-regime-round1.md/.json`；run elapsed 17.7s；0 LLM。

| variant (full net R) | BTC closed/net | BTC gross | XAUT closed/net | XAUT gross | 结论 |
|---|---:|---:|---:|---:|---|
| baseline | 141 / −100.81 | −14.58 | 109 / −131.26 | −28.59 | baseline |
| `vp_range_off` (H1) | 135 / −89.18 | −8.58 | 101 / −110.86 | −20.59 | range off 略好，但仍大负 |
| `vp_trend_wide_stop` (H2, 1.5 ATR) | 39 / **−19.10** | **+1.11** | 68 / −56.68 | −12.20 | **最大改善**；fee 降；BTC gross 转正；XAUT 仍负 |
| `vp_trend_adx22` (H3) | 113 / −64.04 | −0.69 | 80 / −77.62 | −9.60 | 减少弱趋势；改善但不及宽止损 |
| `vp_trend_no_bos` (H4) | 116 / −65.26 | +2.91 | 86 / −97.36 | −18.16 | BTC 改善，XAUT 改善有限 |
| `vp_trend_patterns_only` (H5) | 112 / −66.84 | −0.15 | 80 / −88.40 | −14.51 | 与 no_bos 类似 |

- 结论：**range branch 去掉；宽止损（cost geometry）是第一优先**（fee_R 仍 ~0.5R/trade）；XAUT 在所有变体都仍负，尚未找到它的可行结构；触发/ADX 过滤有改善但不足以转正。
- 未做：移动止损；未改 schema；未用 read；未做目标/入场偏移测试。

## Round 2 — 预注册组合（4 变体；基于 Round1，非网格）

- `vp_trend_wide1p5_adx22`：宽止损 1.5 + ADX≥22
- `vp_trend_wide1p5_no_bos`：宽止损 1.5 + 无 BOS（CHoCH/pattern）
- `vp_trend_wide1p5_adx22_no_bos`：三者组合
- `vp_trend_wide2p0`：宽止损 2.0（进一步 fee_R）
文件：`step4-research-vp-regime-round2.md`（待跑）。

## Round 2 结果（预注册 4 个组合；0 LLM；16.4s）

文件：`step4-research-vp-regime-round2.md/.json`。

| variant (full) | BTC closed/net | BTC gross | BTC dev/val net | XAUT closed/net | XAUT gross | XAUT dev/val net |
|---|---:|---:|---|---:|---:|---|
| `vp_trend_wide1p5_adx22` | 25 / **−5.26** | **+6.20** | −2.83 / −2.43 | 54 / −34.76 | −1.40 | −16.65 / −18.11 |
| `vp_trend_wide1p5_no_bos` | 31 / −12.03 | +3.30 | −8.22 / −3.81 | 56 / −51.40 | −12.66 | −32.18 / −19.22 |
| `vp_trend_wide1p5_adx22_no_bos` | 22 / −5.98 | +3.62 | −2.27 / −3.71 | 42 / −29.72 | −1.86 | −20.18 / −9.54 |
| `vp_trend_wide2p0` | 13 / −11.52 | −4.22 | −9.03 / −2.49 | 54 / −34.86 | −5.97 | −15.48 / −19.38 |

**vp_regime 结论（停止该策略方向）**：
- 最好的是 `vp_trend_wide1p5_adx22`（range off + stop 1.5 ATR + macro ADX≥22）：BTC 25 closed / 44% win / gross +6.2R / **net −5.26R**（fee 11.45R）；XAUT 54 closed / 25.9% / gross −1.40 / net −34.76R。**没有 net 为正的版本**；BTC 只是接近盈亏平衡（n=25 很小，val net −2.43），XAUT 仍显著为负。`wide1p5_adx22_no_bos` 类似。
- 停止理由：两轮预注册结构变体（baseline + round1 5 + round2 4）已覆盖 range/branch、止损几何、ADX 过滤、触发类型；**没有在 dev+val 两 symbol 上出现 net 正、交易数足够的结果**；继续在 BTC 上微调将过拟合（n=25）。
- 记录 best-on-dev 候选：`vp_trend_wide1p5_adx22`（BTC 形态）仅作 “near-breakeven” 记录，不作为生产候选；XAUT 结构不成立。
- 未做：移动止损、trailing/partial、target 变换、market entry（新策略会做）；不改变 Step1/2/3。

## 下一步（Round 3 / 新策略）

- 不开更多 vp_regime 参数；进入新策略（按计划）：
  1. `ema_trend`：只 EMA（21/55/200 或 8/21/55）+ ATR，简单趋势/回踩；固定 SL/TP；0 LLM；market/limit 需明确；
  2. `squeeze_breakout`：volatility/Donchian/squeeze，无 VP；同样固定 SL/TP。
- 0 LLM；研究 runner 需扩展为多策略（strategy registry）与 market entry 模拟；先实现 `ema_trend`，再视结果决定 `squeeze_breakout`。

# Step 2 一次性数值校准 / 启发式抽样（2026-12-18）

> 性质：**一次性验证**，不是 workflow/CI 门禁；不新增依赖、不改代码/配置。目的：确认 Observation v1 的数值计算无明显错误、启发式字段的默认行为是否合理。

## 1. 数值计算：独立参考实现对照（真实 BTC 15m 窗口 240 bars，ts=2026-11-30 15:30 UTC）

环境无 TA-Lib / pandas_ta（未安装）；用独立 Python/pandas 参考公式重算（EMA 递归、Wilder RSI、ATR rolling、OBV 循环、MACD 显式、BB、Stoch、MFI、ADX Wilder、Donchian、VWAP、CMF 权重）与本项目 `indicators.py` 对照：

| 指标 | 结果 |
|---|---|
| EMA8 / EMA21 | diff 0 / 1.5e-11 |
| RSI14 | diff 0 |
| ATR14 | diff 0 |
| OBV | diff 0 |
| MACD / signal / hist | diff ≤ 2.2e-11 |
| Bollinger upper | diff 0 |
| Stoch K/D | diff 0 |
| Stoch RSI K | diff 0 |
| MFI14 | diff 0 |
| ADX / +DI / -DI | diff 0 |
| Donchian upper/lower | diff 0 |
| VWAP(20) | diff 0 |
| CMF(20) | diff 0 |

- 说明：第一次 MACD hist 对照出现差异，排查为**参考脚本参数 bug**（把 slow=26 当 signal 周期传给 `ref_ema(m,s)`，应为 9）；修正后一致。本项目实现无需改。
- 口径提醒（与交易软件可能有小差）：RSI/ADX 用 Wilder 平滑；ATR 用 **rolling mean**（非 Wilder RMA）；BB 用 pandas `std()`（样本标准差 ddof=1，部分平台用总体标准差）；VWAP 用典型价 `(H+L+C)/3 × volume`；StochRSI 为 RSI(14) 后 14 周期随机 + 3/3 平滑；MFI 标准；OBV/CMF 标准。若以后要与 TradingView 数值逐位对齐，可再临时按平台口径比对，不影响结构。

## 2. 无未来函数（no-lookahead）一次性检查

- 做法：把同一数据根截断到目标 ts（BTC/XAUT klines `open_time<=ts`、derived `ts<=ts`），用相同代码重算 Observation，与完整数据根结果做 JSON diff。
- 结果：**除 `created_at` 外完全一致**（38,135 bytes，key 相同 `a1dc1222d3a8`）；`window_at`/`prior_day_vp`/`cross_asset` 均只用 ≤ ts 数据；`pivot_indices` 需右侧 `right` 根确认（确认 bar 已在窗口内）。
- 结论：该样本无未来泄漏；这是抽查，不是全量证明（结构上所有输入来自 `window_at`+`load_derived(end_ms=ts)`+截断 prior-day/cross 对齐）。

## 3. 启发式规则抽样（24 个 ts，BTC，等间隔；两周期合计 48 个 timeframe 观察）

| 项 | 默认规则 | 抽样结果（24 ts） | 评价/建议 |
|---|---|---|---|
| swing pivot | left/right=3；swing_lookback=180 | 用于结构/Fib/levels | 合理；更短 pivot 更敏感、更长更稳，Step3 反馈再调 |
| BOS/CHoCH | pivot 后首根收盘突破；prior 结构 HH/HL vs LH/LL 判定；mixed→breakout；event_lookback=24 | structure events：bos 53、choch 43、breakout 77（48 tf-obs；含 24-bar 内多次/持续出现） | 频率偏高但可解释（同一事件在 24-bar 窗口内被多个相邻 ts 看到）；`market_structure` 只保留 last_bos/last_choch + 最近 8 events；Step3 可按 age 过滤；如需更安静可把 `structure.event_lookback_bars` 降到 12 或只保留每方向最近一次（未改） |
| 背离 | pivot left/right=3；lookback=120；max_age=12；min_gap=5；RSI/MACD hist/OBV/CVD | 平均 1.6 个/tf-ts；hidden 与 regular 均有（CVD/OBV hidden 较多） | 频率可控；背离是启发式定义（不是交易信号）；按 age/strength 过滤；默认不改 |
| Fib basis | 最近 swing high/low 哪个更近决定 up/down；标准回撤/扩展比例；band_ratios 0.382/0.5/0.618/0.786 | basis down 11 / up 13（均衡）；bands 合流到 levels | ratio 标准；basised 规则简单（最近两个 swing）；不是唯一画法，作为水平带候选；Step3/几何可用可不用 |
| 整数关口 | 按价格量级选 step（1000/500、100/50…）；per_side=2；进 bands | 每 ts ~6–8 个 round levels；常与 Fib/VP 合流 | 规则透明；仅作 confluence 弱权重 0.4–0.55；不改 |
| level score / merge | merge_atr=0.35；权重 VP=1+0.6*strength+touches*0.15、prior_day 2.0/1.2、fib 0.95、round 0.4–0.55、swing 0.8；多源加成 | 平均 support 7.5 / resistance 7.9（cap 8）；合并后 sources 2–4 常见 | 权重是启发式排序（不是概率）；默认合理；后续可按样本/使用效果调 |
| 区带触碰/守住/突破 | 窗口内 candle 的 high/low 与 zone 重叠即 touch；close 在 zone 外上/下为 hold/break；`role=broken` 若 breaks>holds；最近 touched 窗口（micro 120 / macro 60 bars） | zones 平均 7/tf；touches/holds/breaks 有分布 | 语义是近似；当前窗口有限（不是全历史）；够用于语境，非精确统计 |
| K 线形态 | 最近 6 bar；doji/hammer/shooting/engulfing/inside/outside/marubozu/spinning/harami/tweezer/三兵三鸦/星线；按单 bar 规则 | 平均 pattern 命中较多（doji/inside/outside/engulfing 常见；三兵/三鸦较少） | 多标签同时出现是正常的；Step3 不应把每个 pattern 当强信号；可后续加 strength/去重（未改） |

- 抽样中：cross_asset 24/24 可用（XAUT peer 在旧根存在）；warnings 24/24（旧根缺 taker/top LS + liquidations，预期）；avg events/ts≈8、avg div/ts≈1.6、avg zones/tf≈7、levels sup/res≈7.5/7.9。
- 结论：启发式字段**行为/频率看起来合理、无崩溃/空值异常**；但“是否对 Step3/策略有用”需要 Step3 反馈，不是现在能证明的；默认参数先保持，不为了调参而调参。

## 4. 建议（一次性 vs workflow）

- **不需要加入 workflow/CI**：数值正确性由现有单测（函数级）+ 本次一次性对照保证；以后改指标公式时再重跑一次即可。
- 若未来要定期防回归：只需保留现有 `test_obs_indicators.py`；不要把 TA-Lib/TradingView 依赖加进项目。
- 本轮**未改代码/配置**；仅记录结果。

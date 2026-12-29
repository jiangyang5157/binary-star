# Step 2 — Liquidation Estimates v1

> 状态：已实现，2026-12-24。仅属于 Step2 Observation；未接入 TimesFM。

## 定位

`liquidation_estimates` 是从现有 K 线、OI、taker flow 推导出的**估算清算簇**，
不是实际强平订单数据。两者在 Observation 中分开：

- `positioning.liquidations`：真实全市场清算事件；当前没有公开源，仍为 unavailable；
- `liquidation_estimates`：本模块的结构估计，带 `estimated=true` 和 `method`。

## 在 Observation 中的位置

顶层新增一组，与 `positioning`、`levels` 同级，不塞进 `positioning`，避免把“观测”
和“估算”混在一起：

```json
{
  "liquidation_estimates": {
    "available": true,
    "estimated": true,
    "method": "synthetic_leverage_clusters_v1",
    "intensity_scale": "within_side_max_1",
    "reason": null,
    "as_of_ts": 1797336000000,
    "lookback_bars": 192,
    "price": 45495.4,
    "atr": 242.542857,
    "counts": {"long": 2, "short": 2},
    "long_liquidation": [
      {"price": 42492.02, "intensity": 1.0, "distance_atr": 12.3829, "distance_pct": -6.6015}
    ],
    "short_liquidation": [
      {"price": 45660.8, "intensity": 1.0, "distance_atr": 0.6819, "distance_pct": 0.3636}
    ]
  }
}
```

- `long_liquidation` 的簇都在当前价格下方，`short_liquidation` 都在当前价格上方。
- `distance_atr` 是离当前价格的 ATR 距离，`distance_pct` 是以当前价格为基准的百分比距离。
- `intensity` 只在同一侧内部归一化到最高峰为 1；**不能拿它与另一侧的 intensity 比较**，
  它也不是美元金额或实际清算量。
- `counts` 是该侧保留的簇数量。`available=true` 但两个列表为空是合法结果：有足够数据，
  只是没有识别到满足条件的簇。

## 输入和时点

输入来自 Step1 raw window/derived：

- micro K 线（当前 15m）：close、high、low、volume；取最近 `lookback_bars=192` 根；
- open_interest；
- taker_long_short_ratio；
- 当前 micro close 与 micro ATR；
- 参数来自 `config/observation.yaml -> liquidation_estimates`。

OI/taker 当前是 1h，K 线是 15m。实现不做数组下标错位拼接，而是**按时间做 as-of 对齐**：
每根 K 线只使用时间戳不晚于它、且不超过 `max_staleness_ms`（默认 2h）的最新值。
所有 derived 行还须满足 `ts <= observation ts`；不会读未来行。

数据不足、序列缺失、过期、价格/ATR 无效，或 `enabled=false`，返回：

```json
{"available": false, "reason": "missing_taker_long_short_ratio", ...,
 "counts": {"long": 0, "short": 0}, "long_liquidation": [], "short_liquidation": []}
```

`quality.derived.liquidation_estimates` 反映该计算的可用性；真实 `liquidations` 仍为缺失。

## 计算摘要

保留 main 的 `LiquidationEstimator` 逻辑及默认假设：

- 成交量 > 21-bar 均量 × 1.5 且 OI 增量 > 0 时，视为累积；
- taker 比值 > 1.05 时投射多头强平（50x → -2%，25x → -4%）；
- taker 比值 < 0.95 时投射空头强平（50x → +2%，25x → +4%）；
- 剔除已经被当前价格穿过的簇，再按当前价上下重新归类；
- 在价格网格上累计 OI 增量为权重，Gaussian 平滑后取峰值，每侧最多 2 个。

偏离 main 仅在于：时间戳对齐（必要的 1h→15m 适配）、显式的 missing/reason 和距离字段。
main 里的 `weight_25x` 实际从未参与计算，因此这里没有引入一个无效权重。

## 版本与边界

- 算法/假设由 Observation config 的 `liquidation_estimates` 段把参数带入 config hash
  和 observation key；改参数会生成新版本，不覆盖旧 observations。
- 本项暂不接入 Forecast/TimesFM。若以后加入，应转换为固定通道（例如最近上下簇的 ATR 距离），
  且复用本纯函数而不是读取 Observation JSON。这样 Forecast 仍只依赖 Step1。
- 固定 25x/50x、taker 阈值、峰值平滑等是假设，不是实际杠杆分布；不应把其强弱描述成
  真实清算金额。此特征在 Python 中确定性计算，并作为 Step2 Observation 的 8 个标准 slice 之一
  （`liquidation_estimates`，附带 `estimated: true` 标记）随 `LLMStrategyInput` 一并提供给 LLM 参考。

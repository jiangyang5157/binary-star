# Step4 research data audit（新根 observations；0 LLM）

> root=`/Users/yangjiang/workspace/binary-star/data`; symbols=['BTCUSDT', 'XAUTUSDT']; dev ts<1792108800000; fields counted only if non-null on observation.

## BTCUSDT

- n=8717；bad_json=0；ts=1781913600000..1797602400000；dev=5664 / val=3053
- months: {'2026-06': 528, '2026-07': 1488, '2026-08': 1488, '2026-09': 1440, '2026-10': 1488, '2026-11': 1440, '2026-12': 845}
- regimes: {'range': 2580, 'trend_up': 2652, 'trend_down': 3485}
- vol_states: {'compressing': 2672, 'normal': 4088, 'expanding': 1849, 'extreme': 108}；squeeze_states: {'normal': 6496, 'squeeze': 2221}；donchian_breakouts=831
- quality warnings: {'liquidations unavailable: Binance has no public market-wide endpoint (treated as': 8717, "optional derived unavailable: ['taker_long_short_ratio', 'top_long_short_account": 7306, 'optional derived unavailable: []': 1411}
- missing fields:

  - 无（所有字段在全部 observations 非空）

## XAUTUSDT

- n=8717；bad_json=0；ts=1781913600000..1797602400000；dev=5664 / val=3053
- months: {'2026-06': 528, '2026-07': 1488, '2026-08': 1488, '2026-09': 1440, '2026-10': 1488, '2026-11': 1440, '2026-12': 845}
- regimes: {'trend_down': 3463, 'range': 2576, 'trend_up': 2678}
- vol_states: {'compressing': 2961, 'normal': 3476, 'expanding': 1861, 'extreme': 419}；squeeze_states: {'normal': 7478, 'squeeze': 1239}；donchian_breakouts=1028
- quality warnings: {'liquidations unavailable: Binance has no public market-wide endpoint (treated as': 8717, "optional derived unavailable: ['taker_long_short_ratio', 'top_long_short_account": 7306, 'optional derived unavailable: []': 1411}
- missing fields:

  - 无（所有字段在全部 observations 非空）

## 使用提示

- 字段可用性全量；但 `taker/top LS` 只有近 ~29.4d（不在上表字段；quality 中有 optional derived warning 时旧段没有）→ 不要作为全期过滤条件。
- `donchian.broke_upper/broke_lower` 只在当前 bar 上，无历史序列；squeeze 用当前 `bandwidth_percentile`/`squeeze.state` 近似（非 prior-bar squeeze）。
- regime 分布/分 split 是过拟合风险的检查：任何在 dev 上挑出的候选都要看 val 与两个 symbol。

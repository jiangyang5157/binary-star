# Step4 research data audit（新根 observations；0 LLM）

> root=`/Users/yangjiang/workspace/binary-star/data`; symbols=['BTCUSDT', 'XAUTUSDT']; dev ts<1792108800000; fields counted only if non-null on observation.

## BTCUSDT

- n=34654；bad_json=0；ts=1735257600000..1797633000000；dev=31584 / val=3070
- months: {'2024-12': 240, '2025-01': 1488, '2025-02': 1344, '2025-03': 1488, '2025-04': 1440, '2025-05': 1488, '2025-06': 1440, '2025-07': 1488, '2025-08': 1488, '2025-09': 1440, '2025-10': 1488, '2025-11': 1440, '2025-12': 1488, '2026-01': 1488, '2026-02': 1344, '2026-03': 1488, '2026-04': 1440, '2026-05': 1488, '2026-06': 1440, '2026-07': 1488, '2026-08': 1488, '2026-09': 1440, '2026-10': 1488, '2026-11': 1440, '2026-12': 862}
- regimes: {'trend_down': 12630, 'range': 10398, 'trend_up': 11626}
- vol_states: {'normal': 15708, 'compressing': 10890, 'expanding': 7664, 'extreme': 392}；squeeze_states: {'squeeze': 8940, 'normal': 25714}；donchian_breakouts=3391
- quality warnings: {'liquidations unavailable: Binance has no public market-wide endpoint (treated as': 34654, 'cross asset XAUTUSDT unavailable: peer window unavailable': 34654, "optional derived unavailable: ['taker_long_short_ratio', 'top_long_short_account": 33244, 'optional derived unavailable: []': 1410}
- missing fields:

  - 无（所有字段在全部 observations 非空）

## XAUTUSDT

- n=12161；bad_json=0；ts=1775743200000..1797631200000；dev=9092 / val=3069
- months: {'2026-04': 1028, '2026-05': 1488, '2026-06': 1440, '2026-07': 1488, '2026-08': 1488, '2026-09': 1440, '2026-10': 1488, '2026-11': 1440, '2026-12': 861}
- regimes: {'trend_up': 3622, 'range': 3608, 'trend_down': 4931}
- vol_states: {'normal': 4848, 'expanding': 2713, 'compressing': 4068, 'extreme': 532}；squeeze_states: {'normal': 10478, 'squeeze': 1683}；donchian_breakouts=1475
- quality warnings: {'liquidations unavailable: Binance has no public market-wide endpoint (treated as': 12161, "optional derived unavailable: ['taker_long_short_ratio', 'top_long_short_account": 10750, 'optional derived unavailable: []': 1411}
- missing fields:

  - 无（所有字段在全部 observations 非空）

## 使用提示

- 字段可用性全量；但 `taker/top LS` 只有近 ~29.4d（不在上表字段；quality 中有 optional derived warning 时旧段没有）→ 不要作为全期过滤条件。
- `donchian.broke_upper/broke_lower` 只在当前 bar 上，无历史序列；squeeze 用当前 `bandwidth_percentile`/`squeeze.state` 近似（非 prior-bar squeeze）。
- regime 分布/分 split 是过拟合风险的检查：任何在 dev 上挑出的候选都要看 val 与两个 symbol。

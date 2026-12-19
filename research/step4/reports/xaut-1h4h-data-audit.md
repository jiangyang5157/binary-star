# Step4 research data audit（新根 observations；0 LLM）

> root=`/Users/yangjiang/workspace/binary-star/data_xaut_1h4h`; symbols=['XAUTUSDT']; dev ts<1792108800000; fields counted only if non-null on observation.

## XAUTUSDT

- n=1396；bad_json=0；ts=1777550400000..1797638400000；dev=1011 / val=385
- months: {'2026-04': 3, '2026-05': 186, '2026-06': 180, '2026-07': 186, '2026-08': 186, '2026-09': 180, '2026-10': 186, '2026-11': 180, '2026-12': 109}
- regimes: {'range': 330, 'trend_down': 762, 'trend_up': 304}
- vol_states: {'normal': 540, 'compressing': 433, 'expanding': 300, 'extreme': 123}；squeeze_states: {'normal': 1095, 'squeeze': 301}；donchian_breakouts=155
- quality warnings: {'liquidations unavailable: Binance has no public market-wide endpoint (treated as': 1396, 'cross asset BTCUSDT unavailable: peer window unavailable': 1396, "optional derived unavailable: ['taker_long_short_ratio', 'top_long_short_account": 1220, 'optional derived unavailable: []': 176}
- missing fields:

  - 无（所有字段在全部 observations 非空）

## 使用提示

- 字段可用性全量；但 `taker/top LS` 只有近 ~29.4d（不在上表字段；quality 中有 optional derived warning 时旧段没有）→ 不要作为全期过滤条件。
- `donchian.broke_upper/broke_lower` 只在当前 bar 上，无历史序列；squeeze 用当前 `bandwidth_percentile`/`squeeze.state` 近似（非 prior-bar squeeze）。
- regime 分布/分 split 是过拟合风险的检查：任何在 dev 上挑出的候选都要看 val 与两个 symbol。

# Step 1 / Step 2 数据清单（自动生成）

> 生成：`scripts/data_inventory.py --root backtest`；只读（Step2 样本在内存构建，不写 observation/不写数据根）。
> 生成时间：2026-12-18T11:13:32Z；profile=`15m_1h`；Step2 observation 版本 `1`。

## 一、Step 1 原始数据（raw）

布局：`<root>/<SYMBOL>/history/<interval>.jsonl`（klines）+ `history/derived/<kind>.jsonl` + `manifest.json`。

| Symbol | 类别 | 文件 | 行数 | 大小 | 覆盖范围（UTC） | 字段数 |
|---|---|---|---:|---:|---|---:|
| BTCUSDT | klines 15m（micro） | `BTCUSDT/history/15m.jsonl` | 4,165 | 1.02 MB | 2026-11-01 23:00 → 2026-12-15 08:00 | 11 |
| BTCUSDT | klines 1h（macro） | `BTCUSDT/history/1h.jsonl` | 1,041 | 263.1 KB | 2026-11-01 23:00 → 2026-12-15 07:00 | 11 |
| BTCUSDT | derived `open_interest` | `BTCUSDT/history/derived/open_interest.jsonl` | 706 | 34.8 KB | 2026-11-15 23:00 → 2026-12-15 08:00 | 2 |
| BTCUSDT | derived `long_short_ratio` | `BTCUSDT/history/derived/long_short_ratio.jsonl` | 706 | 34.4 KB | 2026-11-15 23:00 → 2026-12-15 08:00 | 2 |
| BTCUSDT | derived `funding_rate` | `BTCUSDT/history/derived/funding_rate.jsonl` | 131 | 6.2 KB | 2026-11-02 00:00 → 2026-12-15 08:00 | 2 |
| XAUTUSDT | klines 15m（micro） | `XAUTUSDT/history/15m.jsonl` | 4,167 | 1005.6 KB | 2026-11-01 23:00 → 2026-12-15 08:30 | 11 |
| XAUTUSDT | klines 1h（macro） | `XAUTUSDT/history/1h.jsonl` | 1,041 | 254.4 KB | 2026-11-01 23:00 → 2026-12-15 07:00 | 11 |
| XAUTUSDT | derived `open_interest` | `XAUTUSDT/history/derived/open_interest.jsonl` | 706 | 34.4 KB | 2026-11-15 23:00 → 2026-12-15 08:00 | 2 |
| XAUTUSDT | derived `long_short_ratio` | `XAUTUSDT/history/derived/long_short_ratio.jsonl` | 706 | 34.4 KB | 2026-11-15 23:00 → 2026-12-15 08:00 | 2 |
| XAUTUSDT | derived `funding_rate` | `XAUTUSDT/history/derived/funding_rate.jsonl` | 177 | 8.2 KB | 2026-11-16 00:00 → 2026-12-15 08:00 | 2 |

**Step 1 汇总**：

| Symbol | raw 行数 | raw 大小 | 字节/行 | klines 字段 | derived 字段 | 备注 |
|---|---:|---:|---:|---|---|---|
| BTCUSDT | 6,749 | 1.35 MB | 209.1 | 11 | open_interest=2, long_short_ratio=2, funding_rate=2 | liquidations 无公开 API（按缺失）；taker/top LS 为新增项（旧根未采） |
| XAUTUSDT | 6,797 | 1.31 MB | 201.4 | 11 | open_interest=2, long_short_ratio=2, funding_rate=2 | liquidations 无公开 API（按缺失）；taker/top LS 为新增项（旧根未采） |

klines 字段（11）：`close`, `close_time`, `high`, `low`, `open`, `open_time`, `quote_volume`, `taker_buy_base`, `taker_buy_quote`, `trades`, `volume`

derived 字段：`open_interest`(ts, open_interest)、`long_short_ratio`/`taker_long_short_ratio`/`top_long_short_accounts`(ts, long_short_ratio)、`funding_rate`(ts, funding_rate)；`liquidations` 无文件。

## 二、Step 2 Observation（转化后的观测数据）

分组（timeframe-first + 全局）：`timeframes.micro/macro` → `price/trend/momentum/volatility/volume/vp/divergences/patterns/events`；全局 → `context/levels/positioning/cross_asset/regime/quality/version/window/params`。

| Symbol | 样本 ts | 大小 | 总叶子值 | 数值 | null | 列表元素 | 数据指标叶子（排除 params/version/window/quality/context） | 数值指标 | key |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| BTCUSDT | 1797321600000 (2026-12-15T08:15:00Z) | 33.0 KB | 1,730 | 1,185 | 39 | 251 | 1,539 | 1,034 | `cffd5235db37` |
| XAUTUSDT | 1797321600000 (2026-12-15T08:15:00Z) | 35.4 KB | 1,876 | 1,278 | 31 | 294 | 1,685 | 1,127 | `6d61ad9b845e` |

**按顶层组（字节 / 叶子）**：

| Symbol | 组 | 字节 | 叶子 | 数值 |
|---|---|---:|---:|---:|
| BTCUSDT | `timeframes` | 17.6 KB | 939 | 672 |
| BTCUSDT | `levels` | 6.5 KB | 386 | 272 |
| BTCUSDT | `params` | 2.4 KB | 143 | 134 |
| BTCUSDT | `regime` | 2.1 KB | 81 | 0 |
| BTCUSDT | `cross_asset` | 2.0 KB | 91 | 64 |
| BTCUSDT | `positioning` | 865 B | 35 | 24 |
| BTCUSDT | `quality` | 681 B | 18 | 4 |
| BTCUSDT | `context` | 311 B | 15 | 8 |
| BTCUSDT | `version` | 252 B | 9 | 1 |
| BTCUSDT | `window` | 128 B | 6 | 4 |
| BTCUSDT | `created_at` | 34 B | 1 | 0 |
| BTCUSDT | `schema` | 16 B | 1 | 0 |
| BTCUSDT | `key` | 14 B | 1 | 0 |
| BTCUSDT | `stage` | 13 B | 1 | 0 |
| BTCUSDT | `ts` | 13 B | 1 | 1 |
| BTCUSDT | `symbol` | 9 B | 1 | 0 |
| BTCUSDT | `schema_version` | 1 B | 1 | 1 |
| XAUTUSDT | `timeframes` | 19.6 KB | 1,055 | 753 |
| XAUTUSDT | `levels` | 6.9 KB | 416 | 284 |
| XAUTUSDT | `params` | 2.4 KB | 143 | 134 |
| XAUTUSDT | `regime` | 2.1 KB | 81 | 0 |
| XAUTUSDT | `cross_asset` | 1.9 KB | 91 | 64 |
| XAUTUSDT | `positioning` | 874 B | 35 | 24 |
| XAUTUSDT | `quality` | 681 B | 18 | 4 |
| XAUTUSDT | `context` | 309 B | 15 | 8 |
| XAUTUSDT | `version` | 252 B | 9 | 1 |
| XAUTUSDT | `window` | 128 B | 6 | 4 |
| XAUTUSDT | `created_at` | 34 B | 1 | 0 |
| XAUTUSDT | `schema` | 16 B | 1 | 0 |
| XAUTUSDT | `key` | 14 B | 1 | 0 |
| XAUTUSDT | `stage` | 13 B | 1 | 0 |
| XAUTUSDT | `ts` | 13 B | 1 | 1 |
| XAUTUSDT | `symbol` | 10 B | 1 | 0 |
| XAUTUSDT | `schema_version` | 1 B | 1 | 1 |

**按 timeframe 子组（叶子 / 数值 / 字节）**：

| Symbol | timeframe | 组 | 叶子 | 数值 | 字节 |
|---|---|---|---:|---:|---:|
| BTCUSDT | micro | `available` | 1 | 0 | 4 B |
| BTCUSDT | micro | `interval` | 1 | 0 | 5 B |
| BTCUSDT | micro | `bars` | 1 | 1 | 3 B |
| BTCUSDT | micro | `last_ts` | 1 | 1 | 13 B |
| BTCUSDT | micro | `price` | 15 | 15 | 277 B |
| BTCUSDT | micro | `trend` | 100 | 72 | 2.0 KB |
| BTCUSDT | micro | `momentum` | 44 | 32 | 818 B |
| BTCUSDT | micro | `volatility` | 36 | 29 | 781 B |
| BTCUSDT | micro | `volume` | 47 | 36 | 953 B |
| BTCUSDT | micro | `vp` | 169 | 125 | 3.0 KB |
| BTCUSDT | micro | `divergences` | 0 | 0 | 2 B |
| BTCUSDT | micro | `patterns` | 32 | 11 | 541 B |
| BTCUSDT | micro | `events` | 28 | 16 | 472 B |
| BTCUSDT | macro | `available` | 1 | 0 | 4 B |
| BTCUSDT | macro | `interval` | 1 | 0 | 4 B |
| BTCUSDT | macro | `bars` | 1 | 1 | 3 B |
| BTCUSDT | macro | `last_ts` | 1 | 1 | 13 B |
| BTCUSDT | macro | `price` | 15 | 15 | 278 B |
| BTCUSDT | macro | `trend` | 116 | 84 | 2.2 KB |
| BTCUSDT | macro | `momentum` | 44 | 32 | 825 B |
| BTCUSDT | macro | `volatility` | 35 | 31 | 762 B |
| BTCUSDT | macro | `volume` | 47 | 36 | 957 B |
| BTCUSDT | macro | `vp` | 137 | 101 | 2.5 KB |
| BTCUSDT | macro | `divergences` | 0 | 0 | 2 B |
| BTCUSDT | macro | `patterns` | 24 | 8 | 413 B |
| BTCUSDT | macro | `events` | 42 | 25 | 692 B |
| XAUTUSDT | micro | `available` | 1 | 0 | 4 B |
| XAUTUSDT | micro | `interval` | 1 | 0 | 5 B |
| XAUTUSDT | micro | `bars` | 1 | 1 | 3 B |
| XAUTUSDT | micro | `last_ts` | 1 | 1 | 13 B |
| XAUTUSDT | micro | `price` | 15 | 15 | 266 B |
| XAUTUSDT | micro | `trend` | 115 | 84 | 2.2 KB |
| XAUTUSDT | micro | `momentum` | 44 | 32 | 809 B |
| XAUTUSDT | micro | `volatility` | 36 | 29 | 767 B |
| XAUTUSDT | micro | `volume` | 47 | 36 | 924 B |
| XAUTUSDT | micro | `vp` | 150 | 111 | 2.6 KB |
| XAUTUSDT | micro | `divergences` | 42 | 34 | 826 B |
| XAUTUSDT | micro | `patterns` | 32 | 11 | 551 B |
| XAUTUSDT | micro | `events` | 52 | 26 | 903 B |
| XAUTUSDT | macro | `available` | 1 | 0 | 4 B |
| XAUTUSDT | macro | `interval` | 1 | 0 | 4 B |
| XAUTUSDT | macro | `bars` | 1 | 1 | 3 B |
| XAUTUSDT | macro | `last_ts` | 1 | 1 | 13 B |
| XAUTUSDT | macro | `price` | 15 | 15 | 274 B |
| XAUTUSDT | macro | `trend` | 115 | 84 | 2.2 KB |
| XAUTUSDT | macro | `momentum` | 44 | 32 | 820 B |
| XAUTUSDT | macro | `volatility` | 35 | 31 | 748 B |
| XAUTUSDT | macro | `volume` | 47 | 36 | 917 B |
| XAUTUSDT | macro | `vp` | 121 | 89 | 2.1 KB |
| XAUTUSDT | macro | `divergences` | 63 | 51 | 1.2 KB |
| XAUTUSDT | macro | `patterns` | 16 | 5 | 274 B |
| XAUTUSDT | macro | `events` | 58 | 28 | 1006 B |

**结构/列表计数（样本）**：

| Symbol | support/resistance/at_price | zones(micro/macro) | divergences(micro/macro) | patterns(micro/macro) | events(micro/macro) |
|---|---|---|---|---|---|
| BTCUSDT | 6/8/0 | 8/6 | 0/0 | 8/6 | 5/7 |
| XAUTUSDT | 8/7/1 | 6/5 | 2/3 | 8/4 | 9/10 |

## 三、转化比 / 投影

| Symbol | 现有决策点 ts（feature 数） | Step2 样本大小 | Step1 raw 总大小 | Step1 raw/ts | Step2 全量投影 | Step2/raw 总大小 | Step2 指标叶子/ts | Step2 全量指标叶子投影 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT | 1,416 | 33.0 KB | 1.35 MB | 996 B | 45.57 MB | 33.9× | 1,539 | 2,179,224 |
| XAUTUSDT | 1,418 | 35.4 KB | 1.31 MB | 966 B | 48.98 MB | 37.5× | 1,685 | 2,389,330 |

解读：
- Step 1 是**原始事实**：kline 行（每行 11 字段）+ derived 行（每行 2 字段）；每 30m 决策点只对应少量 raw 行，但需要整段窗口（240 15m + 336 1h + derived lookback）才能计算。
- Step 2 是**压缩后的观测**：每个决策点一个 JSON；不是 raw 拷贝，而是把窗口/历史压缩为 trend/momentum/volatility/volume/VP/levels/divergences/positioning/cross-asset/regime 等可读事实；数值叶子远多于 raw 字段，但每 ts 行数固定、与窗口长度无关。
- 投影按现有 feature/read ts 数估算（新根/新网格会有差异）；实际写盘：observation/<ts>_<key>.json；旧根未写 observation（只读样本）。
- 未纳入：liquidations（无公开 API）、orderbook/逐笔（Step1 未采）、图片（不持久化；runtime 由 snapshot generator 生成）。


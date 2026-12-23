# XAUT data-quality note

## 异常

`data/live_fut_15m/XAUTUSDT/history/derived/open_interest.jsonl` 在 2026-10-15 有 4 个
异常小时间值：

| UTC 时间 | 原值 | 官方归档值 |
|---|---:|---:|
| 2026-10-15 11:00 | 0.0 | 13810.735 |
| 2026-10-15 12:00 | 261.758 | 13743.699 |
| 2026-10-15 13:00 | 0.0 | 13693.638 |
| 2026-10-15 14:00 | 0.0 | 13709.195 |

前值约 13773，后值约 14328；这些点与前后相差一个数量级，且不能在 `log(open_interest)`
中使用。原本任何包含该时段的 1024h 上下文都会失败：659 个 4h 起点中只有 402 个能生成
positioning 输入。

## 修复

从 Binance 官方归档
`https://data.binance.vision/data/futures/um/daily/metrics/XAUTUSDT/XAUTUSDT-metrics-2026-10-15.zip`
的 `sum_open_interest` 字段取同一整点值，替换这 4 行；其余值未改。归档 SHA-256：
`0b21000d22d8bd686ca5d223bd20609ab1c84c773d81ff4397408479b4038a5e`。
修复前文件备份 SHA-256：
`20edeeb6108bfd31e2f9c366055c60af6653df4cd95d01572cfdeb7b8faeeb0b`。
修复后所有 XAUT 规格的 659 个 4h 起点都能生成输入，`skipped=0`。

这是上游数据源的真实异常，不是模型修复；报告和对照基线均使用修复后的 OI。
任何后续使用 OI 的步骤应沿用同一修复并保留这一记录。

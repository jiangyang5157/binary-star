# swing_1h_4h regime 阈值校准（BTC 180d shadow，4h/1h）

> 生成：2026-12-16T10:54:15+00:00 · legacy features=1409（backtest 29.4d）· swing features=1089（180d；calib 前 653 / holdout 436）
> 目标：保持 **regime 占比** 与 legacy 15m/1h 一致；只用 calib 切片选阈值，holdout 仅验证。指标 bar 长度不缩放（EMA9/21/50/200 等）；LS/OI 阈值保留。

## 阈值（旧 → 新）

| 阈值 | legacy 旧值 | swing 校准值 |
|---|---:|---:|
| trend_intensity_threshold | 0.2 | **0.199** |
| trend_intensity_strong | 0.4 | **0.389** |
| volatility_baseline_ratio | 1.25 | **1.161** |
| volatility_extreme_ratio | 2.2 | **2.511** |
| squeeze_threshold | 1.0 | **0.976** |
| min_volume_participation_ratio | 1.0 | **0.962** |
| cvd_intensity_threshold | 0.25 | **0.25** |
| cvd_intensity_extreme | 0.5 | **0.5** |

## regime 占比对照（legacy / swing calib / swing holdout）

| 布尔 | legacy | swing calib | swing holdout |
|---|---:|---:|---:|
| IS_TREND | 0.5358 | 0.533 | 0.489 |
| IS_TREND_STRONG | 0.181 | 0.179 | 0.167 |
| IS_EXPANDING | 0.2009 | 0.202 | 0.271 |
| IS_CHAOS | 0.0142 | 0.015 | 0.0 |
| IS_SQUEEZING | 0.2527 | 0.253 | 0.227 |
| HAS_VOLUME_SURGE | 0.3769 | 0.377 | 0.406 |
| HAS_CVD_MOMENTUM | 0.0 | 0.0 | 0.0 |

- legacy CVD 目标占比：HAS_CVD_MOMENTUM=0.0；extreme=0.0（按旧阈值 0.25/0.5 现算）→ **两周期均≈0，CVD 阈值保留旧值 0.25/0.5**（不强行造阈值）
- 说明：占比匹配是**结构目标**，不保证收益；calib/holdout 占比接近 legacy 表示 regime 定义尺度已对齐；holdout 差异反映市场分布漂移。

- **已写回** `config/timeframes/swing_1h_4h/distill.yaml`（profile hash/distill_version 随之变化 → 需重建 swing features）。


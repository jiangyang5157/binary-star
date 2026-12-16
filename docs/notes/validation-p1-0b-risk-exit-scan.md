# P1-0b 探索：风险宽度 / min_rr × exit 扫描（只读预研，0 LLM）

> 生成：2026-12-16T04:15:03+00:00 · data_root=`backtest` · 脚本：`scripts/validate_risk_scan.py`（只读；不改 config/数据/audit）。
> 固定当前 LLM read；改 vp_trend 的 `structural_buffer_atr`（倍数）/ `min_sl_atr` / `min_rr` 与 exit policy；重算策略 action → 仲裁 → 成本后重放（fee 0.001/边 + SL buffer；不做合约无 funding）。
> net R=主口径；gross=零费率无 buffer 同 exit；acc=live 单仓位近似；avg fee_R=2·fee·entry/risk 均值；be_fee=盈亏平衡每边费率（gross_buf/(2Σentry/risk)，若 >0）。探索性（28 天单样本，未多折），不构成验收。

## BTCUSDT（当前 exit：BE 1.0 / trail.start 0.5 / dist 1.0）

| 方案 | orders | closed | TP/SL | 胜率 | gross R | **net R** | train/test net | acc 单仓位 net | avg risk% | avg fee_R | 盈亏平衡 fee/边 | closed 按策略 (net R / risk%) |
|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---|
| base | 222 | 126 | 21/105 | 23.0% | +5.28 | **-48.95** | -45.76 / -3.19 | -22.19（108 单） | 0.68 | 0.371 | 0.005% | vp_trend: 123单 -47.88R 0.68%；vp_range: 3单 -1.06R 0.71% |
| loose_exit_2_2_2 | 222 | 126 | 48/78 | 44.4% | +22.09 | **-27.11** | -19.62 / -7.48 | -0.83（96 单） | 0.68 | 0.371 | 0.042% | vp_trend: 123单 -28.08R 0.68%；vp_range: 3单 +0.97R 0.71% |
| risk1.5x | 152 | 86 | 23/63 | 33.7% | +5.06 | **-18.69** | -10.61 / -8.09 | -7.26（68 单） | 1.0 | 0.259 | 0.016% | vp_trend: 83单 -17.63R 1.01%；vp_range: 3单 -1.06R 0.71% |
| risk2.0x | 90 | 46 | 12/34 | 32.6% | +5.05 | **-7.92** | -5.22 / -2.70 | -4.53（40 单） | 1.14 | 0.233 | 0.041% | vp_trend: 43单 -6.86R 1.17%；vp_range: 3单 -1.06R 0.71% |
| risk1.5x_minrr1.5 | 56 | 29 | 5/24 | 37.9% | +4.59 | **-5.61** | -3.71 / -1.90 | -6.36（35 单） | 0.79 | 0.327 | 0.041% | vp_trend: 26单 -4.55R 0.8%；vp_range: 3单 -1.06R 0.71% |
| risk2.0x_minrr2.0 | 12 | 8 | 0/8 | 25.0% | -1.22 | **-4.66** | -3.80 / -0.86 | -1.82（9 单） | 0.89 | 0.28 | — | vp_trend: 5单 -3.60R 0.99%；vp_range: 3单 -1.06R 0.71% |
| risk1.5x_loose_exit | 152 | 86 | 41/45 | 50.0% | +21.23 | **-2.06** | -0.11 / -1.96 | -1.34（65 单） | 1.0 | 0.259 | 0.090% | vp_trend: 83单 -3.04R 1.01%；vp_range: 3单 +0.97R 0.71% |
| risk2.0x_loose_exit | 90 | 46 | 26/20 | 60.9% | +20.53 | **+9.45** | +7.02 / +2.42 | +1.39（40 单） | 1.14 | 0.233 | 0.188% | vp_trend: 43单 +8.47R 1.17%；vp_range: 3单 +0.97R 0.71% |
| risk2.0x_minrr2_loose_exit | 12 | 8 | 0/8 | 25.0% | -0.91 | **-3.32** | -0.93 / -2.39 | -0.49（9 单） | 0.89 | 0.28 | — | vp_trend: 5单 -4.30R 0.99%；vp_range: 3单 +0.97R 0.71% |

说明：
- `base`：当前生效配置（应复现 P0-1 live R）
- `loose_exit_2_2_2`：只放宽 exit：BE 2.0 / trail.start 2.0 / trail.dist 2.0
- `risk1.5x`：trend 止损缓冲×1.5、min_sl_atr 1.0；overrides={'structural_buffer_atr': 1.875, 'min_sl_atr': 1.0}
- `risk2.0x`：trend 止损缓冲×2.0、min_sl_atr 1.0；overrides={'structural_buffer_atr': 2.5, 'min_sl_atr': 1.0}
- `risk1.5x_minrr1.5`：×1.5 + min_rr≥1.5；overrides={'structural_buffer_atr': 1.875, 'min_sl_atr': 1.0, 'min_rr': 1.5}
- `risk2.0x_minrr2.0`：×2.0 + min_rr≥2.0；overrides={'structural_buffer_atr': 2.5, 'min_sl_atr': 1.0, 'min_rr': 2.0}
- `risk1.5x_loose_exit`：×1.5 + 放宽 exit；overrides={'structural_buffer_atr': 1.875, 'min_sl_atr': 1.0}
- `risk2.0x_loose_exit`：×2.0 + 放宽 exit；overrides={'structural_buffer_atr': 2.5, 'min_sl_atr': 1.0}
- `risk2.0x_minrr2_loose_exit`：×2.0 + min_rr≥2 + 放宽 exit；overrides={'structural_buffer_atr': 2.5, 'min_sl_atr': 1.0, 'min_rr': 2.0}

## XAUTUSDT（当前 exit：BE 1.5 / trail.start 1.0 / dist 1.5）

| 方案 | orders | closed | TP/SL | 胜率 | gross R | **net R** | train/test net | acc 单仓位 net | avg risk% | avg fee_R | 盈亏平衡 fee/边 | closed 按策略 (net R / risk%) |
|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---|
| base | 40 | 23 | 2/21 | 17.4% | +2.07 | **-19.00** | -14.18 / -4.81 | -11.04（21 单） | 0.32 | 0.771 | 0.002% | vp_trend: 22单 -20.01R 0.32%；vp_range: 1单 +1.02R 0.35% |
| loose_exit_2_2_2 | 40 | 23 | 5/18 | 30.4% | +2.29 | **-18.30** | -13.49 / -4.81 | -4.96（19 单） | 0.32 | 0.771 | 0.004% | vp_trend: 22单 -21.14R 0.32%；vp_range: 1单 +2.83R 0.35% |
| risk1.5x | 19 | 9 | 2/7 | 44.4% | +5.85 | **-2.36** | -2.36 / +0.00 | +1.13（10 单） | 0.38 | 0.71 | 0.084% | vp_trend: 8单 -3.38R 0.39%；vp_range: 1单 +1.02R 0.35% |
| risk2.0x | 13 | 5 | 1/4 | 40.0% | +4.37 | **+0.33** | +0.33 / +0.00 | +2.08（6 单） | 0.33 | 0.756 | 0.108% | vp_trend: 4单 -0.68R 0.32%；vp_range: 1单 +1.02R 0.35% |
| risk1.5x_minrr1.5 | 13 | 5 | 1/4 | 60.0% | +6.93 | **+0.40** | +0.40 / +0.00 | +2.97（6 单） | 0.26 | 0.971 | 0.136% | vp_trend: 4单 -0.62R 0.24%；vp_range: 1单 +1.02R 0.35% |
| risk2.0x_minrr2.0 | 5 | 3 | 0/3 | 33.3% | +2.53 | **-0.73** | -0.73 / +0.00 | -0.73（4 单） | 0.3 | 0.883 | 0.088% | vp_trend: 2单 -1.74R 0.28%；vp_range: 1单 +1.02R 0.35% |
| risk1.5x_loose_exit | 19 | 9 | 2/7 | 44.4% | +6.29 | **-0.41** | -0.41 / +0.00 | +2.95（10 单） | 0.38 | 0.71 | 0.091% | vp_trend: 8单 -3.25R 0.39%；vp_range: 1单 +2.83R 0.35% |
| risk2.0x_loose_exit | 13 | 5 | 1/4 | 60.0% | +4.90 | **+0.99** | +0.99 / +0.00 | +2.44（6 单） | 0.33 | 0.756 | 0.122% | vp_trend: 4单 -1.84R 0.32%；vp_range: 1单 +2.83R 0.35% |
| risk2.0x_minrr2_loose_exit | 5 | 3 | 0/3 | 66.7% | +4.10 | **+1.39** | +1.39 / +0.00 | +1.39（4 单） | 0.3 | 0.883 | 0.147% | vp_trend: 2单 -1.44R 0.28%；vp_range: 1单 +2.83R 0.35% |

说明：
- `base`：当前生效配置（应复现 P0-1 live R）
- `loose_exit_2_2_2`：只放宽 exit：BE 2.0 / trail.start 2.0 / trail.dist 2.0
- `risk1.5x`：trend 止损缓冲×1.5、min_sl_atr 1.0；overrides={'structural_buffer_atr': 3.0, 'min_sl_atr': 1.0}
- `risk2.0x`：trend 止损缓冲×2.0、min_sl_atr 1.0；overrides={'structural_buffer_atr': 4.0, 'min_sl_atr': 1.0}
- `risk1.5x_minrr1.5`：×1.5 + min_rr≥1.5；overrides={'structural_buffer_atr': 3.0, 'min_sl_atr': 1.0, 'min_rr': 1.5}
- `risk2.0x_minrr2.0`：×2.0 + min_rr≥2.0；overrides={'structural_buffer_atr': 4.0, 'min_sl_atr': 1.0, 'min_rr': 2.0}
- `risk1.5x_loose_exit`：×1.5 + 放宽 exit；overrides={'structural_buffer_atr': 3.0, 'min_sl_atr': 1.0}
- `risk2.0x_loose_exit`：×2.0 + 放宽 exit；overrides={'structural_buffer_atr': 4.0, 'min_sl_atr': 1.0}
- `risk2.0x_minrr2_loose_exit`：×2.0 + min_rr≥2 + 放宽 exit；overrides={'structural_buffer_atr': 4.0, 'min_sl_atr': 1.0, 'min_rr': 2.0}

## 结论（人工解读；自动数字见上表）
- 若 `risk×1.5/2.0` 把 avg risk% 拉高、avg fee_R 降低，同时 gross R 不塌 → 成本结构改善，值得进 v2 搜索空间（需配合多折/更多数据验证）。
- 若 `loose_exit` + 风险宽度组合仍 `net R` 深负 → 入场/毛 edge 不足是主因，调参无法解决，应转向策略/特征/周期/数据或停。
- 若某个组合只在 train 好、test 差或只在单仓位近似下接近 0 → 不要据此上线；仅作为 v2 搜索方向 + kill gate 依据。
- 本脚本只读，未改任何配置/数据/audit。


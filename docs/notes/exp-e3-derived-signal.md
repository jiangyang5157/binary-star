# E3 派生数据信号诊断（BTC 60d shadow，0 LLM）

> 生成：2026-12-16T10:17:00+00:00 · ts=2881；forward 收益从该 ts 的 micro 收盘起算（4h/8h/24h）；OI 变化 = 最近两个小时 OI；LS=global 多空账户比；funding=最近费率。

## forward 4h

| 特征 | Pearson | Spearman | 样本 |
|---|---:|---:|---:|
| oi_chg_pct | -0.0018 | 0.027 | 2873 |
| ls | -0.1254 | -0.0206 | 2873 |
| funding | 0.0023 | 0.0294 | 2873 |

## forward 8h

| 特征 | Pearson | Spearman | 样本 |
|---|---:|---:|---:|
| oi_chg_pct | 0.0021 | 0.0171 | 2865 |
| ls | -0.1438 | -0.0453 | 2865 |
| funding | -0.0209 | 0.0522 | 2865 |

## forward 24h

| 特征 | Pearson | Spearman | 样本 |
|---|---:|---:|---:|
| oi_chg_pct | -0.0174 | 0.0189 | 2833 |
| ls | -0.2219 | -0.0736 | 2833 |
| funding | -0.0208 | 0.0063 | 2833 |

## 分组：oi_chg_pct（forward 24h，单位 %）

| 分组 | n | 平均收益% | 正比例% | 中位% |
|---|---:|---:|---:|---:|
| Q1(low) | 710 | -0.98 | 39.2 | -0.65 |
| Q2 | 708 | -0.81 | 39.0 | -0.44 |
| Q3 | 707 | -0.79 | 42.6 | -0.30 |
| Q4(high) | 708 | -1.05 | 40.8 | -0.37 |

## 分组：ls（forward 24h，单位 %）

| 分组 | n | 平均收益% | 正比例% | 中位% |
|---|---:|---:|---:|---:|
| Q1(low) | 710 | -0.89 | 40.1 | -0.56 |
| Q2 | 707 | -0.17 | 42.7 | -0.23 |
| Q3 | 712 | -0.31 | 47.9 | -0.14 |
| Q4(high) | 704 | -2.27 | 30.7 | -1.10 |

## 分组：funding（forward 24h，单位 %）

| 分组 | n | 平均收益% | 正比例% | 中位% |
|---|---:|---:|---:|---:|
| <0 | 337 | +0.25 | 51.9 | +0.06 |
| >=0 | 2496 | -1.06 | 38.8 | -0.51 |

## 作为过滤器的增量（base 订单按派生条件过滤；0 LLM；LS 中位=2.5075）

| 过滤 | accepted closed | accepted net | test | 4 周窗 | 6 折 | gate |
|---|---:|---:|---:|---|---|---|
| all（不过滤） | 52 | -29.80 | -10.57 | [-8.56, -6.51, -7.29, -7.45] | [-6.58, -5.62, -2.86, -2.58, -6.24, -5.92] | FAIL:test_beats_baseline,test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive |
| OI chg < 0 | 23 | -17.10 | -8.58 | [-4.94, -3.55, 0.53, -9.14] | [-4.94, -3.61, 0.06, -0.02, -1.47, -7.11] | FAIL:test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive |
| OI chg >= 0 | 40 | -18.97 | -2.44 | [-3.66, -8.72, -8.13, 1.55] | [-1.69, -4.42, -6.29, -2.56, -5.08, 1.06] | FAIL:test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive |
| LS < median | 28 | -18.19 | -4.21 | [-7.28, -3.64, -3.05, -4.21] | [-6.58, -4.35, 0, -1.47, -1.58, -4.21] | FAIL:test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive |
| LS >= median | 24 | -11.61 | -6.36 | [-1.27, -2.86, -4.24, -3.24] | [0, -1.27, -2.86, -1.11, -4.65, -1.71] | FAIL:test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive |
| funding < 0 | 5 | -2.54 | -2.01 | [0, 0, -0.53, -2.01] | [0, 0, 0, -0.53, 0, -2.01] | FAIL:test_positive,folds_positive,fills_total,fills_test,breakeven_fee,accepted_total_positive,train_positive |
| funding >= 0 | 48 | -27.45 | -8.75 | [-8.56, -6.51, -6.76, -5.62] | [-6.58, -5.62, -2.86, -2.05, -6.24, -4.09] | FAIL:test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive |

**解读**：相关性接近 0 / 分组无单调差异 → OI/LS/funding 在 60d 30m 上无可用的简单方向信号；若过滤后仍不过门禁 → 不值得把派生数据作为简单过滤器；若有明显信号 → 设计特征/策略（E4）。


# swing_1h_4h（micro=1h/macro=4h，180d shadow）：真实产物评估（BTCUSDT，swing_1h_4h，rule-read 0 LLM）

> 生成：2026-12-16T11:01:24+00:00 · data_root=`/tmp/bs_swing` · 区间 2026-06-12T00:00:00+00:00 .. 2026-12-10T08:00:00+00:00（182.3d）· 决策 ts=1089 · 网格=240m（micro=1h/macro=4h）
> 成本：fee 0.001/边 + SL buffer（来自 execution/symbol）；pending 240min → fill_window 4 micro bars；accepted=live 单仓位近似。
> 门禁：与**零基线**（baseline total=0，即绝对门槛：test>1R、accepted/train>0、≥2/3 折正、fills≥15/test≥5、breakeven fee≥0.0008）比较；并非相对某候选。

## 核心指标

| 口径 | 订单/成交/closed | net R | 毛 R | fee R | 每笔净 R | 每笔毛 R | 每笔 fee R | win% | breakeven fee/边 | avg risk% | max DD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| all（不滤重叠） | 64/29/29 | **-7.29** | +3.81 | +11.10 | -0.251 | +0.131 | +0.383 | 31.03 | 0.000344 | 0.667 | -8.28 |
| accepted（单仓位） | 57/24/24 | **-7.10** | +2.65 | +9.75 | -0.296 | +0.110 | +0.406 | 29.17 | 0.000272 | 0.646 | -8.50 |

- accepted closed=24（fills=24，no_fill=32，open=0）；skip overlap=7

## 分段 / 折 / 周窗 / bootstrap

| 口径 | net R | closed |
|---|---:|---:|
| train（70%）| -4.79 | 18 |
| test（30%）| -2.31 | 6 |
| 3 折 F1 | -3.49 | 7 |
| 3 折 F2 | -1.30 | 11 |
| 3 折 F3 | -2.31 | 6 |
| 6 折 F1 | -0.24 | 3 |
| 6 折 F2 | -3.25 | 4 |
| 6 折 F3 | -0.06 | 6 |
| 6 折 F4 | -1.24 | 5 |
| 6 折 F5 | -1.09 | 2 |
| 6 折 F6 | -1.22 | 4 |
| 4 周窗 W1（06-12..07-27）| -2.66 | 5 |
| 4 周窗 W2（07-27..09-10）| -0.89 | 8 |
| 4 周窗 W3（09-10..10-25）| -2.33 | 7 |
| 4 周窗 W4（10-26..12-10）| -1.22 | 4 |

- bootstrap（accepted closed pnls, 3000 次）：95% CI [-14.94, +0.32] · P(>0)=0.031
- 3 折 folds：[-3.49, -1.3, -2.31]；6 折：[-0.24, -3.25, -0.06, -1.24, -1.09, -1.22]
- 4 周窗：[-2.66, -0.89, -2.33, -1.22]
- read.macro 分布：{'RANGE': 348, 'TREND_DOWN': 317, 'TREND_UP': 244, 'COILING': 180}

## 门禁（零基线）

- **FAIL**：{'test_beats_baseline': False, 'test_positive': False, 'folds_positive': False, 'fills_total': True, 'fills_test': True, 'breakeven_fee': False, 'accepted_total_positive': False, 'train_positive': False, 'train_test_not_opposite': True}
- 通过项：['fills_total', 'fills_test', 'train_test_not_opposite']；失败项：['test_beats_baseline', 'test_positive', 'folds_positive', 'breakeven_fee', 'accepted_total_positive', 'train_positive']

## 解读要点

- **每笔毛 edge ≈ +0.110R/笔 vs 每笔 fee ≈ +0.406R/笔**（avg risk 0.646%）。
- 若毛 edge 仍 ≈0 且不过门禁 → 高周期/宽风险并未带来可覆盖成本的 edge；若毛 edge 转正且覆盖 fee → 才值得下一步（更多样本/LLM 对照/策略适配）。
- 局限：swing 的指标/regime 阈值用「与 legacy 相同 regime 占比」校准（见 exp-swing-calibration），非逐参数优化；180d、单品种 BTC、rule-read；4h 决策样本仍有限；regime 阈值/指标长度可再研究。


# 阶段 2：确定性模板/几何/否决/置信度引擎（0 LLM、只读评估）

> 2026-12-17 · `scripts/stage2_geometry_engine.py`。借鉴 main Phase-1：模板 pullback/dle_mean_reversion/hit_and_run（momentum/sweep/liquidity_hunt 不复活）；几何：atr=macro ATR、buffer=0.75、max_entry=1.2 ATR、min_rr 1.0/1.2、chaos×0.65、锚点=POC/HVN/LVN、目标=VAH/上方节点或 VAL/下方节点、无锚点/太远且强趋势→market+kinetic 1.0 ATR。
> 方向/模板由**确定性规则**选（非 LLM）：chaos→hit_and_run；squeeze→dle；trend→pullback；else→dle；pullback 方向=trend intensity 符号；dle=向 POC 反向；hit_and_run=CVD/bar 方向。无 LLM、未改旧策略/产物；只读 shadow。

> 注意：我们 liquidations 为空，无清算簇（主分支 hit_and_run 的簇入口退化为 kinetic）；无 LLM 分类器；本阶段只测「确定性规则方向 + 主分支式几何/exit」是否有毛 edge。

## BTC 29.4d（主根；15m/1h；30m 网格）

### exit_policy

- orders/closed: 162/92 · **net -21.97R** · gross +4.54 / fee +26.51 · win 32.6% · TP/SL/no_fill/open 13/79/69/1
- train/test: -17.19 / **-4.78**（test closed 34）· 3 折 [-11.8, -4.88, -5.3] · 4 周窗 [-9.9, -5.99, -2.83, -3.25]
- bootstrap: [-39.83,-3.16] P(>0)=0.011 · 零基线门禁: FAIL（过 ['fills_total', 'fills_test', 'train_test_not_opposite']；不过 ['test_beats_baseline', 'test_positive', 'folds_positive', 'breakeven_fee', 'accepted_total_positive', 'train_positive']）
- 方向正确率（模板方向）：4h 48.6% (681) · 24h 55.4% (754)
- 模板触发: {'dle_mean_reversion': 748, 'pullback': 641, 'hit_and_run': 20} · 已平仓 per template: {'dle_mean_reversion': (133, -30.85), 'pullback': (159, -53.11)}
- 拒绝原因: {'no_anchor': 183, 'too_far': 429, 'no_target': 126, 'rr_low': 103}

### static_sl_tp

- orders/closed: 107/62 · **net -14.05R** · gross +3.85 / fee +17.90 · win 32.3% · TP/SL/no_fill/open 20/42/44/1
- train/test: -12.90 / **-1.15**（test closed 19）· 3 折 [-10.62, -5.43, 1.99] · 4 周窗 [-5.83, -6.48, -1.69, -0.05]
- bootstrap: [-40.06,15.41] P(>0)=0.145 · 零基线门禁: FAIL（过 ['fills_total', 'fills_test', 'train_test_not_opposite']；不过 ['test_beats_baseline', 'test_positive', 'folds_positive', 'breakeven_fee', 'accepted_total_positive', 'train_positive']）
- 方向正确率（模板方向）：4h 48.6% (681) · 24h 55.4% (754)
- 模板触发: {'dle_mean_reversion': 748, 'pullback': 641, 'hit_and_run': 20} · 已平仓 per template: {'dle_mean_reversion': (133, -48.8), 'pullback': (153, -52.99)}
- 拒绝原因: {'no_anchor': 183, 'too_far': 429, 'no_target': 126, 'rr_low': 103}

## XAUT 29.4d（主根；15m/1h；30m 网格）

### exit_policy

- orders/closed: 107/69 · **net -55.58R** · gross -5.03 / fee +50.55 · win 29.0% · TP/SL/no_fill/open 14/55/37/1
- train/test: -38.87 / **-16.71**（test closed 19）· 3 折 [-4.53, -31.11, -19.94] · 4 周窗 [-8.59, -12.37, -22.86, -11.75]
- bootstrap: [-77.83,-31.92] P(>0)=0.0 · 零基线门禁: FAIL（过 ['fills_total', 'fills_test', 'train_test_not_opposite']；不过 ['test_beats_baseline', 'test_positive', 'folds_positive', 'breakeven_fee', 'accepted_total_positive', 'train_positive']）
- 方向正确率（模板方向）：4h 51.9% (727) · 24h 50.1% (683)
- 模板触发: {'pullback': 606, 'dle_mean_reversion': 701, 'hit_and_run': 102} · 已平仓 per template: {'pullback': (125, -92.87), 'dle_mean_reversion': (89, -136.87), 'hit_and_run': (69, -3.55)}
- 拒绝原因: {'too_far': 570, 'no_anchor': 108, 'no_target': 206, 'rr_low': 91}

### static_sl_tp

- orders/closed: 87/53 · **net -32.32R** · gross +1.72 / fee +34.04 · win 28.3% · TP/SL/no_fill/open 15/38/33/1
- train/test: -21.98 / **-10.34**（test closed 15）· 3 折 [-2.32, -16.43, -13.57] · 4 周窗 [-5.24, 4.04, -22.31, -8.81]
- bootstrap: [-61.15,-0.65] P(>0)=0.025 · 零基线门禁: FAIL（过 ['fills_total', 'fills_test', 'train_test_not_opposite']；不过 ['test_beats_baseline', 'test_positive', 'folds_positive', 'breakeven_fee', 'accepted_total_positive', 'train_positive']）
- 方向正确率（模板方向）：4h 51.9% (727) · 24h 50.1% (683)
- 模板触发: {'pullback': 606, 'dle_mean_reversion': 701, 'hit_and_run': 102} · 已平仓 per template: {'pullback': (125, -58.37), 'dle_mean_reversion': (89, -156.07), 'hit_and_run': (69, 4.18)}
- 拒绝原因: {'too_far': 570, 'no_anchor': 108, 'no_target': 206, 'rr_low': 91}

## BTC 60d shadow（15m/1h；30m 网格）

### exit_policy

- orders/closed: 286/162 · **net -66.44R** · gross +3.92 / fee +70.36 · win 25.3% · TP/SL/no_fill/open 21/141/123/1
- train/test: -56.23 / **-10.21**（test closed 59）· 3 折 [-25.52, -30.75, -10.17] · 4 周窗 [-12.56, -31.58, -16.22, -6.08]
- bootstrap: [-91.42,-42.2] P(>0)=0.0 · 零基线门禁: FAIL（过 ['fills_total', 'fills_test', 'train_test_not_opposite']；不过 ['test_beats_baseline', 'test_positive', 'folds_positive', 'breakeven_fee', 'accepted_total_positive', 'train_positive']）
- 方向正确率（模板方向）：4h 49.2% (1413) · 24h 51.1% (1449)
- 模板触发: {'pullback': 1227, 'dle_mean_reversion': 1606, 'hit_and_run': 48} · 已平仓 per template: {'pullback': (219, -89.59), 'dle_mean_reversion': (286, -136.67), 'hit_and_run': (7, 1.05)}
- 拒绝原因: {'too_far': 599, 'no_anchor': 652, 'no_target': 498, 'rr_low': 163}

### static_sl_tp

- orders/closed: 172/97 · **net -22.58R** · gross +13.53 / fee +36.11 · win 36.1% · TP/SL/no_fill/open 35/62/74/1
- train/test: -16.15 / **-6.43**（test closed 40）· 3 折 [-0.83, -18.31, -3.44] · 4 周窗 [-0.52, -8.07, -12.25, -1.75]
- bootstrap: [-53.04,11.62] P(>0)=0.09 · 零基线门禁: FAIL（过 ['fills_total', 'fills_test', 'train_test_not_opposite']；不过 ['test_beats_baseline', 'test_positive', 'folds_positive', 'breakeven_fee', 'accepted_total_positive', 'train_positive']）
- 方向正确率（模板方向）：4h 49.2% (1413) · 24h 51.1% (1449)
- 模板触发: {'pullback': 1227, 'dle_mean_reversion': 1606, 'hit_and_run': 48} · 已平仓 per template: {'pullback': (213, -80.6), 'dle_mean_reversion': (286, -209.87), 'hit_and_run': (7, -8.55)}
- 拒绝原因: {'too_far': 599, 'no_anchor': 652, 'no_target': 498, 'rr_low': 163}

## BTC 180d 1h_4h shadow（1h/4h；4h 网格）

### exit_policy

- orders/closed: 307/108 · **net -34.77R** · gross -5.07 / fee +29.70 · win 25.0% · TP/SL/no_fill/open 10/98/199/0
- train/test: -29.59 / **-5.18**（test closed 22）· 3 折 [-9.97, -13.97, -10.83] · 4 周窗 [-8.08, -7.4, -14.83, -4.46]
- bootstrap: [-53.31,-15.63] P(>0)=0.0 · 零基线门禁: FAIL（过 ['fills_total', 'fills_test', 'train_test_not_opposite']；不过 ['test_beats_baseline', 'test_positive', 'folds_positive', 'breakeven_fee', 'accepted_total_positive', 'train_positive']）
- 方向正确率（模板方向）：4h 48.8% (531) · 24h 50.0% (541)
- 模板触发: {'dle_mean_reversion': 612, 'pullback': 467, 'hit_and_run': 10} · 已平仓 per template: {'dle_mean_reversion': (89, -29.83), 'pullback': (59, -17.38)}
- 拒绝原因: {'too_far': 226, 'rr_low': 81, 'no_target': 217, 'no_anchor': 183}

### static_sl_tp

- orders/closed: 216/78 · **net -41.19R** · gross -19.31 / fee +21.88 · win 24.4% · TP/SL/no_fill/open 19/59/137/0
- train/test: -25.91 / **-15.28**（test closed 17）· 3 折 [-1.69, -16.32, -23.18] · 4 周窗 [1.61, -9.32, -22.35, -11.13]
- bootstrap: [-64.79,-15.29] P(>0)=0.001 · 零基线门禁: FAIL（过 ['fills_total', 'fills_test', 'train_test_not_opposite']；不过 ['test_beats_baseline', 'test_positive', 'folds_positive', 'breakeven_fee', 'accepted_total_positive', 'train_positive']）
- 方向正确率（模板方向）：4h 48.8% (531) · 24h 50.0% (541)
- 模板触发: {'dle_mean_reversion': 612, 'pullback': 467, 'hit_and_run': 10} · 已平仓 per template: {'dle_mean_reversion': (89, -43.41), 'pullback': (59, -40.25)}
- 拒绝原因: {'too_far': 226, 'rr_low': 81, 'no_target': 217, 'no_anchor': 183}

## XAUT 180d 1h_4h shadow（1h/4h；4h 网格）

### exit_policy

- orders/closed: 296/89 · **net -60.70R** · gross -6.96 / fee +53.74 · win 27.0% · TP/SL/no_fill/open 17/72/206/0
- train/test: -41.31 / **-19.38**（test closed 25）· 3 折 [-15.54, -16.96, -28.21] · 4 周窗 [-9.98, -12.95, -18.22, -19.55]
- bootstrap: [-83.02,-38.85] P(>0)=0.0 · 零基线门禁: FAIL（过 ['fills_total', 'fills_test', 'train_test_not_opposite']；不过 ['test_beats_baseline', 'test_positive', 'folds_positive', 'breakeven_fee', 'accepted_total_positive', 'train_positive']）
- 方向正确率（模板方向）：4h 49.8% (542) · 24h 48.5% (525)
- 模板触发: {'pullback': 573, 'dle_mean_reversion': 516} · 已平仓 per template: {'pullback': (68, -36.91), 'dle_mean_reversion': (58, -52.53)}
- 拒绝原因: {'no_target': 222, 'too_far': 223, 'rr_low': 100, 'no_anchor': 162}

### static_sl_tp

- orders/closed: 259/78 · **net -61.10R** · gross -13.81 / fee +47.30 · win 26.9% · TP/SL/no_fill/open 21/57/180/0
- train/test: -51.30 / **-9.81**（test closed 20）· 3 折 [-17.0, -24.64, -19.46] · 4 周窗 [-9.83, -18.34, -19.39, -13.54]
- bootstrap: [-88.21,-29.89] P(>0)=0.001 · 零基线门禁: FAIL（过 ['fills_total', 'fills_test', 'train_test_not_opposite']；不过 ['test_beats_baseline', 'test_positive', 'folds_positive', 'breakeven_fee', 'accepted_total_positive', 'train_positive']）
- 方向正确率（模板方向）：4h 49.8% (542) · 24h 48.5% (525)
- 模板触发: {'pullback': 573, 'dle_mean_reversion': 516} · 已平仓 per template: {'pullback': (68, -27.74), 'dle_mean_reversion': (58, -56.98)}
- 拒绝原因: {'no_target': 222, 'too_far': 223, 'rr_low': 100, 'no_anchor': 162}


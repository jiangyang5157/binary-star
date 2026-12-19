# 单策略 shadow baseline（0 LLM；backtest/BTCUSDT 临时副本重放）

> 2026-12-18 · `scripts/single_strategy_baseline.py --every 4`；复制 `backtest/BTCUSDT` → `/tmp/bs_single_baseline`（主根未动）；复用已有 reads（模型/read 不变）；每个策略单独 `build_decision(single=True)` → `simulate_order`（不写 audit）；同 audit v3 口径（fee 0.001/边 + SL buffer + 单仓位 accepted）。ts=329（每 4 个 read ts 取 1；留 48h 前向；直接 simulate 不写 audit）。**0 LLM 调用**。

## vp_trend

- decisions=329 · chosen=52 · hold/other={'hold': 277} · audit status={} · elapsed=41s
- accepted orders/closed：**49/28** · net **-3.19R** · gross +7.39 / fee +10.58 · win 35.7% · TP/SL/no_fill/open 6/22/21/0
- train/test：-7.98 / **+4.79**（test closed 9）· 3 折 [-5.88, -1.88, 4.57] · 4 周窗 [-5.12, -2.71, -0.55, 5.18]
- bootstrap：{'lo': -12.36, 'hi': 5.97, 'p': 0.247} · 零基线门禁：**FAIL**（过 ['test_beats_baseline', 'test_positive', 'fills_total', 'fills_test', 'train_test_not_opposite']；不过 ['folds_positive', 'breakeven_fee', 'accepted_total_positive', 'train_positive']）

## vp_range

- decisions=329 · chosen=1 · hold/other={'hold': 328} · audit status={} · elapsed=40s
- accepted orders/closed：**1/1** · net **-1.26R** · gross -1.02 / fee +0.24 · win 0.0% · TP/SL/no_fill/open 0/1/0/0
- train/test：+0.00 / **-1.26**（test closed 1）· 3 折 [0, 0, -1.26] · 4 周窗 [0, 0, 0, -1.26]
- bootstrap：{'lo': -1.26, 'hi': -1.26, 'p': 0.0} · 零基线门禁：**FAIL**（过 ['train_test_not_opposite']；不过 ['test_beats_baseline', 'test_positive', 'folds_positive', 'fills_total', 'fills_test', 'breakeven_fee', 'accepted_total_positive', 'train_positive']）

## 读法

- 这是**单策略决策在已有 legacy read 下的基线**（0 LLM），用于后续单策略/LLM/新特征对比；不改变主根/旧 artifacts。
- 与之前 legacy 多策略基线（同一 backtest 根、LLM read、vp_trend/vp_range 仲裁）：BTC accepted 单仓位 net **−22.19R**（报告 `validation-p0-2-*`/`validation-p0-5-*` 口径）；两策略都会受同一 read 与费用结构约束。
- 若单策略各自仍为负/门禁 FAIL → 说明切单策略本身不产生 edge；后续只有选择层（新信号/LLM classifier/非方向）或成本结构才能改变结论。


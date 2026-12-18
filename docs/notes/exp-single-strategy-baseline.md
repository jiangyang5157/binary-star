# 单策略 shadow baseline（0 LLM；backtest/BTCUSDT 临时副本重放）

> 2026-12-18 · `scripts/single_strategy_baseline.py`；复制 `backtest/BTCUSDT` → `/tmp/bs_single_baseline`（主根未动）；复用已有 reads（模型/read 不变）；每个策略单独 `build_decision(single=True)` → `simulate_order`（不写 audit）；同 audit v3 口径（fee 0.001/边 + SL buffer + 单仓位 accepted）。ts=83（每 16 个 read ts 取 1；留 48h 前向；直接 simulate 不写 audit）。**0 LLM 调用**。

## vp_trend

- decisions=83 · chosen=9 · hold/other={'hold': 74} · audit status={} · elapsed=10s
- accepted orders/closed：**9/5** · net **-1.30R** · gross +0.26 / fee +1.56 · win 20.0% · TP/SL/no_fill/open 0/5/4/0
- train/test：-0.99 / **-0.31**（test closed 3）· 3 折 [-0.03, -0.96, -0.31] · 4 周窗 [-0.03, 0, -1.35, 0.08]
- bootstrap：{'lo': -3.09, 'hi': 0.38, 'p': 0.066} · 零基线门禁：**FAIL**（过 ['train_test_not_opposite']；不过 ['test_beats_baseline', 'test_positive', 'folds_positive', 'fills_total', 'fills_test', 'breakeven_fee', 'accepted_total_positive', 'train_positive']）

## vp_range

- decisions=83 · chosen=0 · hold/other={'hold': 83} · audit status={} · elapsed=10s
- accepted orders/closed：**0/0** · net **+0.00R** · gross +0.00 / fee +0.00 · win 0.0% · TP/SL/no_fill/open 0/0/0/0
- train/test：+0.00 / **+0.00**（test closed 0）· 3 折 [0, 0, 0] · 4 周窗 [0, 0, 0, 0]
- bootstrap：{'lo': None, 'hi': None, 'p': None} · 零基线门禁：**FAIL**（过 ['train_test_not_opposite']；不过 ['test_beats_baseline', 'test_positive', 'folds_positive', 'fills_total', 'fills_test', 'breakeven_fee', 'accepted_total_positive', 'train_positive']）

## 读法

- 这是**单策略决策在已有 legacy read 下的基线**（0 LLM），用于后续单策略/LLM/新特征对比；不改变主根/旧 artifacts。
- 与之前 legacy 多策略基线（同一 backtest 根、LLM read、vp_trend/vp_range 仲裁）：BTC accepted 单仓位 net **−22.19R**（报告 `validation-p0-2-*`/`validation-p0-5-*` 口径）；两策略都会受同一 read 与费用结构约束。
- 若单策略各自仍为负/门禁 FAIL → 说明切单策略本身不产生 edge；后续只有选择层（新信号/LLM classifier/非方向）或成本结构才能改变结论。

## 结论与注意

- **0 LLM 单策略重放链路可用**：复制 backtest 根、复用已有 legacy read，对 vp_trend / vp_range 分别 `build_decision(single=True)` + 直接 `simulate_order`（不写 audit）；83 个 ts（read ts 每 16 个取 1，留 48h 前向）。
- **vp_trend**：chosen 9（其余 74 HOLD），accepted 9 / closed 5，**net −1.30R**（gross +0.26 / fee +1.56），win 20%，TP/SL/no_fill = 0/5/4；test −0.31R；3 折 [−0.03,−0.96,−0.31]；4 周窗 [−0.03,0,−1.35,+0.08]；bootstrap P(>0)=0.066；**门禁 FAIL**（fills 9<15、test fills <5 等）。
- **vp_range**：**0 单（83/83 HOLD）**——与既有审计（OHLC 确认 bug + 几乎不交易）一致；该策略当前无实际产出，单策略重放再次确认。
- **与 legacy 多策略对比**：同一 backtest 根、LLM read、多策略仲裁的基线 accepted 单仓位 net **−22.19R**；切成单策略后**没有产生 edge**（vp_trend 仍负、vp_range 不出单）；且本次仅 1/16 抽样（83 ts）→ 只作链路/方向性检查，不能替代全量单策略 baseline。
- **下一步**：如需正式对比，用全量 read ts（或至少 1/4）重跑（预计 5–10 分钟，0 LLM）；P3 旧 mock/arbitrate/legacy patcher 清理仍待做；不要据此开 LLM 方向投入（v2 A/B 已显示方向低于 base）。

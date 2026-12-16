# 阶段 3：小预算 LLM Classifier（Sniper gate WAKE 才调；direction/template/thesis，不碰价格）+ 确定性几何

> 2026-12-17 · `scripts/stage3_llm_classifier.py`· model `deepseek-flash`· prompt_hash `c985f242dda9` · prompt = `config/prompts/classifier_master.md` + `classifier_brief_sniper.md` + snapshot；temp 0；JSON；不调 prompt。
> 事件 = 阶段 1 G9 gate（sparse 因子、top10% confluence、act>=2）在 BTC 180d & XAUT 180d 的 WAKE；几何 = 阶段 2 引擎（pullback/dle/hit_and_run；Shield/anchor/buffer/max_entry/RR-first/kinetic）；V3 flow/V5 energy 否决；0.1%/边 + buffer + ExitPolicy + 单仓位。

## BTC 180d 1h_4h shadow（1h/4h；4h 网格）

- 事件=98 · 调用=98 · tokens in/out=161275/67650 · LLM 决策分布={'BULLISH/pullback': 25, 'BEARISH/pullback': 44, 'NEUTRAL/none': 17, 'BULLISH/hit_and_run': 5, 'BEARISH/hit_and_run': 5, 'BEARISH/dle_mean_reversion': 2} · 有效下单模板={'pullback': 6} · 拒绝/跳过={'no_target': 64, 'neutral': 17, 'rr_low': 3, 'flow_opposes': 4, 'no_anchor': 1, 'dle_forbidden_trend_strong': 1, 'too_far': 2}
- LLM 方向正确率：4h 2/6（33.3%）· 24h 3/6（50.0%）
- **LLM 分类器 + 确定性几何**：orders/closed 5/3 · net **-2.61R**（gross -1.82 / fee +0.79）· TP/SL/no_fill 0/3/2 · win 0.0% · test +0.00 · 3 折 [-1.81, -0.8, 0] · 4 周 [-1.81, -0.8, 0, 0] · bootstrap {'lo': -3.66, 'hi': -1.78, 'p': 0.0} · 门禁 FAIL
- **同事件确定性规则方向 + 同几何（基线）**：orders/closed 7/4 · net **-3.98R**（gross -2.85 / fee +1.13）· TP/SL/no_fill 0/4/3 · test +0.00 · 4 周 [-1.81, -0.8, 0, -1.36] · 门禁 FAIL

## XAUT 180d 1h_4h shadow（1h/4h；4h 网格）

- 事件=111 · 调用=111 · tokens in/out=182325/102654 · LLM 决策分布={'BEARISH/pullback': 75, 'BULLISH/pullback': 9, 'NEUTRAL/none': 20, 'BEARISH/hit_and_run': 2, 'BULLISH/dle_mean_reversion': 3, 'BEARISH/dle_mean_reversion': 2} · 有效下单模板={'pullback': 8, 'hit_and_run': 1} · 拒绝/跳过={'no_target': 72, 'too_far': 3, 'flow_opposes': 4, 'neutral': 20, 'rr_low': 3}
- LLM 方向正确率：4h 5/9（55.6%）· 24h 4/9（44.4%）
- **LLM 分类器 + 确定性几何**：orders/closed 9/4 · net **-4.19R**（gross -1.52 / fee +2.67）· TP/SL/no_fill 1/3/5 · win 25.0% · test +0.00 · 3 折 [-2.27, -1.92, 0] · 4 周 [-2.27, -1.92, 0, 0] · bootstrap {'lo': -7.91, 'hi': 1.5, 'p': 0.05} · 门禁 FAIL
- **同事件确定性规则方向 + 同几何（基线）**：orders/closed 9/4 · net **-2.35R**（gross +0.14 / fee +2.49）· TP/SL/no_fill 1/3/5 · test +0.00 · 4 周 [-2.27, 0, -0.08, 0] · 门禁 FAIL


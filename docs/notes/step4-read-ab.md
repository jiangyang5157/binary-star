# Step4 read A/B（none vs required；一次性；0 LLM 评估；不接 workflow/CI）

> 数据根：`/private/tmp/step4_eval_root`；symbols=['BTCUSDT']；候选规则（预注册）：baseline read_mode=none 的 enter 信号按时间升序前 **24** 个；selected=24 ts；同策略/同参数/同模拟器；read_mode=required 只作 filter/veto（bias 同向 + confidence≥0.55 + alignment≠conflicting；缺失/不符→hold）。

## 0. 候选选择（预注册）

- baseline enter 信号总数：93；取按时间前 24：[1794915000000, 1795035600000, 1795041000000, 1795044600000, 1795122000000, 1795134600000, 1795138200000, 1795192200000, 1795217400000, 1795231800000, 1795330800000, 1795447800000, 1795536000000, 1795584600000, 1795591800000, 1795593600000, 1795872600000, 1795894200000, 1795941000000, 1795942800000, 1795948200000, 1795951800000, 1795978800000, 1796117400000]

## 1. 两臂结果（只在这 N 个候选 ts 上模拟；n 很小，只看方向）

| arm | decisions | enter signals | closed | win rate | net R | avg R | gross R | fee R | max DD | TP/SL | pending timeout | busy skip | read_used |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|
| none | 24 | 24 | 13 | 23.1% | -10.385 | -0.799 | -4.8 | 5.6 | -10.39 | 3/10 | 6 | 5 | 0 |
| required | 24 | 22 | 11 | 18.2% | -10.329 | -0.939 | -5.7 | 4.6 | -11.44 | 2/9 | 6 | 5 | 23 |

## 2. read 过滤/失败

- required arm read_used=23/24；degraded（read unavailable）=1；read gate 原因：{'read_gate': 1, 'read_alignment_ok': 1}
- required arm hold 原因 top：{'read_gate': 1, 'read_alignment_ok': 1, 'observation_read_unavailable': 1}
- baseline arm hold 原因 top：{}

## 3. Step3 read 成本（仅这 N 个候选 ts）

- observation_read artifacts：23（应为 24）；attempts 合计 30（含重试 read 7 条）；usage_total：in=549950 / out=151191 / total=701141 tokens

## 4. 限制

- 候选只取 baseline enter 的前 N 个 → 时间/regime 偏置；两臂只在这 N 个 ts 上模拟，和完整 baseline（1411）不完全可比；
- n 很小；只看 read 过滤是否改善信号质量/flow 是否通；不宣称 accuracy/edge；
- read 只作过滤，不改 entry/SL/TP/qty；Step3 价值最终还需更大样本/Step4 集成验证；
- read 成本只统计这些 ts 的 observation_read usage_total（失败 read 不落 artifact，成本不完整）；


## 5. 运行备注（2026-12-19）

- 24 个预注册候选 ts：**23 条 read 成功**、**1 条失败**（ts=1795584600000：2 attempts，invalid JSON / evidence 超 21 项，不落 read artifact）；required arm 该 ts 因 `observation_read_unavailable` fail-closed hold。
- read usage（成功 23 条，含 7 条 attempts=2）：**in 549,950 / out 151,191 / total 701,141 tokens**；失败 read 的 2 attempts 未计入 → 实际约 **32 attempts、>701k tokens**（估算 ~0.74–0.78M）。
- 过滤结果：24 个候选 → required 22 个 enter、2 个 hold：
  - ts=1794915000000：read 给出 `alignment=conflicting`（bias bearish, confidence .58）→ `read_alignment_ok` gate hold（baseline 该单为 enter）；
  - ts=1795584600000：read 不可用 → fail-closed hold。
- 两臂（仅这 24 个候选 ts 上模拟）：none 13 closed / net −10.385R / win 23.1%；required 11 closed / net −10.329R / win 18.2%。**net R 几乎不变（差 +0.056R，但少 2 单/胜率更低），没有显示出 read 过滤改善信号质量的证据**；n 极小（13/11 closed），不能据此判断 read 无用。
- 结论：**read A/B 未显示增益，而成本 ~0.7M tokens/24 候选；当前不建议给 vp_regime 加 required read**。先回到 **B：重做/迭代 Step4 策略假设**（trend 触发/目标/回补、range regime 定义），等 baseline 至少有合理（gross 不显著负）再考虑 read；Step3 保持冻结，不做进一步成本优化/消费改造。

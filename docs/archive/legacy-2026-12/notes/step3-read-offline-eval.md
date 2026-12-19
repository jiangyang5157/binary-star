# Step3 observation_read 离线 eval（一次性；0 LLM；不接 workflow/CI）

> 数据根：`/private/tmp/step3_eval_root`；symbols=['BTCUSDT']；micro=15m / macro=1h；primary=4 bars / secondary=8 bars（预注册；n 很小，仅看趋势，不是 edge 结论）。

## 口径

- 基准价 = Observation `timeframes.micro.price.close`（决策 micro bar 收盘）；base_time = ts + micro interval。
- primary：`horizon=micro` → 之后 4 个 micro bar；`horizon=macro|both` → 之后 4 个 macro bar；secondary 为同单位 8 bars；diagnostics = 1 micro / 1 macro bar（所有 directional read）。
- forward 目标 = 从 base_time 起首根 interval bar 开始第 N 根 bar 的 close；缺数据不计。
- 命中：bullish & ret>0 或 bearish & ret<0；neutral / horizon=none 不计；基准为同批 directional 的 always-long / 多数方向命中率。
- 不调用 LLM；只读已有 observation_read + Observation + Step1 raw 未来 bars（post-hoc label；不进入 prompt）。

## 1. Grounding / 可靠性

- read 总数：**11**；schema pass：**11**；grounding pass：**11**（pass rate 100.0%）
- attempts 合计：17；含重试 read：6；usage 合计：in=317513 / out=79688 / total=397201 tokens

- 无 grounding/schema 失败。

## 2. 方向命中（primary / secondary，按 read.horizon）

| horizon | window | n directional | hits | hit rate | always-long | majority | neutral share |
|---|---|---:|---:|---:|---:|---:|---:|
| micro | 4×micro bars | 1 | 1 | 100.0% | 100.0% | 100.0% | 0.0% |
| micro | 8×micro bars | 1 | 0 | 0.0% | 0.0% | 100.0% | 0.0% |
| macro | 4×macro bars | 0 | 0 | — | — | — | — |
| macro | 8×macro bars | 0 | 0 | — | — | — | — |
| both | 4×macro bars | 4 | 3 | 75.0% | 0.0% | 100.0% | 0.0% |
| both | 8×macro bars | 4 | 2 | 50.0% | 25.0% | 75.0% | 0.0% |

### Diagnostics（所有 directional reads 汇总）

| window | n directional | hits | hit rate | always-long | majority |
|---|---:|---:|---:|---:|---:|
| 1 micro bar | 5 | 3 | 60.0% | 40.0% | 60.0% |
| 1 macro bar | 5 | 4 | 80.0% | 20.0% | 80.0% |

## 3. 置信度分桶（primary；directional only）

| confidence bucket | n | hits | hit rate |
|---|---:|---:|---:|
| [0.0,0.5) | 0 | 0 | — |
| [0.5,0.6) | 1 | 1 | 100.0% |
| [0.6,0.7) | 4 | 3 | 75.0% |
| [0.7,0.8) | 0 | 0 | — |
| [0.8,1.0) | 0 | 0 | — |

## 4. 限制（必须读）

- n 很小（尤其分桶后），只做趋势观察；不能据此宣称准确率/edge；
- 方向命中 ≠ 交易收益（费用/滑点/入场/止损/仓位未计入）；最终价值看 Step4 `read_mode=required` vs `none` A/B；
- forward 窗口为预注册口径；4 vs 8 bars 都列，避免事后挑窗口；horizon 为 macro/both 时用 macro bars（与 micro 窗口不可直接比较）；
- grounding pass 只验证路径/价格一致，不保证 summary 的语义/事实正确性（需人工/下游 A/B）；
- 旧参考根只有 15m_1h 数据与有限未来窗口；新根重拉后可扩大 N/更长窗口；脚本不接 workflow/CI。


## 5. 本轮运行备注（2026-12-19；旧参考根副本 `/tmp/step3_eval_root`，仅 15m_1h）

- 调度 12 个 ts；**成功落盘 11 条** observation_read；**1 条失败**（ts=1796625000000，2 attempts 后 `ObservationReadError`，不落 artifact）。因此 §1 的 grounding pass 11/11 只针对成功落盘样本；无 schema/grounding 失败的 artifact。
- artifacts 的 attempts 合计 **17**（11 条中 6 条 attempts=2、5 条 attempts=1）；另有失败 read 的 2 attempts 未计入 usage_total → **实际总 attempts ≈ 19**；artifacts `usage_total` = **in 317,513 / out 79,688 / total 397,201 tokens**；失败 read 的 token 未记录（估算约 2×~18k input + output）。
- 11 条成功 read：**6 neutral（horizon=none）**、**5 directional**（micro=1、both=4、macro=0）→ directional n 只有 5；分桶 n=1/4；**只作趋势观察，不能下结论**。
- 方向结果：primary `both` 4×macro bars：3/4 命中（always-long 0%，majority 100%，n=4）；`micro` 4×micro bars：1/1（n=1）；secondary 8 bars：both 2/4、micro 0/1；diagnostics 1 micro 3/5、1 macro 4/5。**没有统计意义**；不据此说 edge。
- 重试 6/11 成功 read（触发：empty response、grounding path/price 错误）；v1.1 grounding 挡住了错误路径/价格，但重试/成本较高。失败 read 的两轮错误（日志）：evidence 路径错 / key_levels price mismatch（`timeframes.macro.vp.vah` 62274 vs 47692）→ 说明 grounding 生效，但模型输出稳定性/成本仍是后续优化点（路径示例、compact observation projection、必要时调整 prompt）。

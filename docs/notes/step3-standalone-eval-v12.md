# Step3 observation_read 离线 eval（一次性；0 LLM；不接 workflow/CI）

> 数据根：`/Users/yangjiang/workspace/binary-star/data`；symbols=['BTCUSDT', 'XAUTUSDT']；micro=15m / macro=1h；primary=4 bars / secondary=8 bars（预注册；n 很小，仅看趋势，不是 edge 结论）。

## 口径

- 基准价 = Observation `timeframes.micro.price.close`（决策 micro bar 收盘）；base_time = ts + micro interval。
- primary：`horizon=micro` → 之后 4 个 micro bar；`horizon=macro|both` → 之后 4 个 macro bar；secondary 为同单位 8 bars；diagnostics = 1 micro / 1 macro bar（所有 directional read）。
- forward 目标 = 从 base_time 起首根 interval bar 开始第 N 根 bar 的 close；缺数据不计。
- 命中：bullish & ret>0 或 bearish & ret<0；neutral / horizon=none 不计；基准为同批 directional 的 always-long / 多数方向命中率。
- 不调用 LLM；只读已有 observation_read + Observation + Step1 raw 未来 bars（post-hoc label；不进入 prompt）。

## 1. Grounding / 可靠性

- read 总数：**119**；schema pass：**119**；grounding pass：**119**（pass rate 100.0%）
- attempts 合计：149；含重试 read：30；usage 合计：in=2843436 / out=643021 / total=3486457 tokens

- 无 grounding/schema 失败。

## 2. 方向命中（primary / secondary，按 read.horizon）

| horizon | window | n directional | hits | hit rate | always-long | majority | neutral share |
|---|---|---:|---:|---:|---:|---:|---:|
| micro | 4×micro bars | 44 | 18 | 40.9% | 43.2% | 56.8% | 0.0% |
| micro | 8×micro bars | 44 | 17 | 38.6% | 45.5% | 54.5% | 0.0% |
| macro | 4×macro bars | 5 | 3 | 60.0% | 40.0% | 60.0% | 0.0% |
| macro | 8×macro bars | 5 | 5 | 100.0% | 0.0% | 100.0% | 0.0% |
| both | 4×macro bars | 5 | 2 | 40.0% | 60.0% | 60.0% | 0.0% |
| both | 8×macro bars | 5 | 0 | 0.0% | 60.0% | 60.0% | 0.0% |

### Diagnostics（所有 directional reads 汇总）

| window | n directional | hits | hit rate | always-long | majority |
|---|---:|---:|---:|---:|---:|
| 1 micro bar | 54 | 19 | 35.2% | 48.1% | 51.9% |
| 1 macro bar | 54 | 24 | 44.4% | 50.0% | 50.0% |

## 3. 置信度分桶（primary；directional only）

| confidence bucket | n | hits | hit rate |
|---|---:|---:|---:|
| [0.0,0.5) | 0 | 0 | — |
| [0.5,0.6) | 53 | 23 | 43.4% |
| [0.6,0.7) | 1 | 0 | 0.0% |
| [0.7,0.8) | 0 | 0 | — |
| [0.8,1.0) | 0 | 0 | — |

### per-symbol（primary；directional only）

| symbol | n directional | hits | hit rate | always-long | majority |
|---|---:|---:|---:|---:|---:|
| BTCUSDT | 25 | 15 | 60.0% | 40.0% | 60.0% |
| XAUTUSDT | 29 | 8 | 27.6% | 48.3% | 51.7% |

### per-macro-regime（primary；directional only）

| macro_regime | n directional | hits | hit rate | always-long | majority |
|---|---:|---:|---:|---:|---:|
| range | 7 | 2 | 28.6% | 57.1% | 57.1% |
| trend_down | 28 | 14 | 50.0% | 46.4% | 53.6% |
| trend_up | 19 | 7 | 36.8% | 36.8% | 63.2% |

## 4. 限制（必须读）

- n 很小（尤其分桶后），只做趋势观察；不能据此宣称准确率/edge；
- 方向命中 ≠ 交易收益（费用/滑点/入场/止损/仓位未计入）；最终价值看 Step4 `read_mode=required` vs `none` A/B；
- forward 窗口为预注册口径；4 vs 8 bars 都列，避免事后挑窗口；horizon 为 macro/both 时用 macro bars（与 micro 窗口不可直接比较）；
- grounding pass 只验证路径/价格一致，不保证 summary 的语义/事实正确性（需人工/下游 A/B）；
- 旧参考根只有 15m_1h 数据与有限未来窗口；新根重拉后可扩大 N/更长窗口；脚本不接 workflow/CI。


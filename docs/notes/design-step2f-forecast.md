# Step 2F — Forecast 层设计 v1

> 状态：设计定稿，2026-12-24。首步已实现；首轮探索性评估见
> [research/forecast_eval/README.md](../../research/forecast_eval/README.md)。
> 没有 deterministic Policy / 自动 live wiring；后续 LLM single-run 仅把 forecast
> quantiles 作为 context，经人工确认才可能提交 live LIMIT。
>
> 后续已增加独立 15m spec 和三组协变量消融；仍不改变首版 1h 无协变量 spec。
>
> 后续也增加了 realized-volatility / range 目标变换；它们仍是 Forecast 层，
> 与具体策略无关。见 `research/forecast_eval/volatility/`。
>
> 范围：只设计并实现 **Forecast（预测）层**。Policy / Strategy、OrderIntent、执行不进入本期实现。

## 1. 目标与不做什么

目标：把“模型对未来的概率预测”从交易策略中独立出来，形成可回放、可复用、可版本化的公共层。

本期做：

- 从 Step1 数据构造时点正确的 Forecast 输入快照；
- 用 TimesFM 3.0 产生不可变的预测分布；
- 保存模型、输入、版本和哈希，支持离线质量评估。

本期不做：

- 不做交易政策、方向、仓位、SL/TP、订单或仓位管理；
- 不接 live，不修改现有 Observation / strategy_decision / execution；
- 不微调模型，不使用训练标签；
- 首版不引入 15m、跨品种、资金费、OI 等额外输入；
- 不自动替换模型，不对“预测好”自动推出“能赚钱”。

## 2. 位置与依赖

Forecast 是 Step1 之后、与 Step2 Observation **并列**的分支，不是 Step2 之后的衍生步骤。

```text
Step1：规范化原始数据
  ├── Step2 Observation（现有蒸馏摘要）→ 现有策略 → OrderIntent
  └── Step2F Forecast（新）→ 未来 Policy → OrderIntent
```

Forecast 直接读取 Step1 的 raw/derived 连续序列，不读取 `observation/`。

- 现有 Step2 Observation 是压缩后的市场事实摘要，明确不保留完整序列；TimesFM 需要的是完整数值上下文。
- Forecast 层不需要“蒸馏数据”、不需要 Observation JSON，也不需要交易标签。
- 后续若某个 Policy 需要 ATR、价值区等特征，由该 Policy 自己声明并读取现有数据；它们不得成为 Forecast 层的隐式依赖。

### 2.1 Timeframe 不继承质量

**预测质量不能从一个 timeframe 自动转移到另一个 timeframe。**

“预测层与执行栅格分开”只表示：

- 预测可以在 1h 栅格上产生；
- 交易执行、止损监控仍可在 15m 循环中运行。

它不表示 1h 的预测结果可以直接当成 15m 预测，也不表示 1h 上验证有效的模型在 15m 上具有同样质量。1h 的预测也没有 15m 的中间路径信息。

`interval` 是每个 ForecastInputSpec 和其哈希的一部分。要做 15m：

- 单独建一个 15m ForecastInputSpec；
- 单独做校准、基线比较和样本外验证；
- 不与 1h 的 key 混用。

## 3. 核心对象与职责

| 对象 | 性质 | 作用 |
|---|---|---|
| `ForecastInputSpec` | 配置 | 规定目标、变换、栅格、T、H、协变量和处理版本 |
| `ForecastInputSnapshot` | 不可变数据 | 某一起点的实际数值输入及时间/来源/哈希 |
| `ForecastModelProfile` | 配置 | 模型版本、权重、后端、精度、限制和许可范围 |
| `Forecast` | 不可变数据 | 某输入快照经某模型得到的预测分布 |
| `ForecastEvaluation` | 离线研究报告 | 预测与之后实现结果的校准/预测质量比较 |
| `Policy / PolicyDecision` | 下一阶段 | 从 Forecast 生成交易动作和 OrderIntent |

边界：

- ForecastModel 不知道 symbol、策略、成本或仓位。
- 一个 Forecast 可被多个 Policy、多个模型实验引用。
- 同一个 Snapshot 可被多个模型使用；比较模型时输入完全相同。
- 更换 Policy 不重新生成 Forecast；更换模型不改变 Policy 代码，但必须重新验证 Policy 是否仍适用。

## 4. 首版范围

已确认的首版输入规格：

```text
symbol:       BTCUSDT
grid:         1h
target:       ln(close)，1 个目标
context T:    1024 根（42.7 天）
horizon H:    72 根（3 天）
covariates:   无
model:        TimesFM 3.0，本地研究环境
```

`log(close)` 指自然对数，不是 log return：

```text
x(t) = ln(close(t))
h 小时累计对数收益 = x(t+h) - x(t)
预测价格 = exp(x 的预测值)
```

直接用 `log(close)` 做目标，是为了从任意未来时点的对数价格分位数减去最后一个已知值，得到累计收益分位数；不能将每一步收益的分位数相加。

T 不是固定参数，也没有“必须是 2 的幂”的要求。TimesFM 内部以 32 步为 patch；`T` 建议取 32 的倍数以减少 padding，但实测 1000、1008、1024 均可正常预测。首版取 1024 是因为覆盖 6 个完整星期，且当前机器实测推理可接受。

H 必须对每次预测明确给出，因为模型的输出长度和未来协变量长度都依赖它；H 是每个 InputSpec 的参数，不是全局常量。

首版 H=72，不是 48：

- 与当前研究 Gate 的 72h 标准周期一致；
- 覆盖 3 天，为多日策略提供更长视野；
- 72 步在 1h 栅格下成本很低；
- 可在同一次 H=72 的预测上评估 1、4、24、48、72 步。

H=72 是预测期限，不是强制持仓时间。退出政策属于下一阶段。

## 5. 时间语义

沿用现有分区的 `ts` 表示最后一根输入 bar 的 `open_time`，但新产物必须另外写清可用与可成交时刻：

| 字段 | 含义 |
|---|---|
| `ts_ms` | 最后一根已收盘输入 bar 的 `open_time`，沿用现有分区约定 |
| `information_cutoff_ms` | 所有输入真实可得的时刻，通常为 `ts_ms + interval_ms` |
| `execution_earliest_ms` | 根据预测形成的动作最早可交给执行层的时刻；不早于 cutoff |
| `context_start_ms` | 第一根输入 bar 的 open time |
| `forecast_start_ms` | 第一个预测目标 bar 的 open time，即最后一根输入的下一根 |

例如一根 14:00–15:00 的 1h bar：`ts=14:00`，输入在 15:00 收盘后可完整使用；预测目标是之后 72 根小时 bar。

规则：

- 任何晚于 `information_cutoff_ms` 的 Kline、funding、OI 等都不能进入输入；
- 只使用已收盘 bar，不使用正在形成的 bar；
- `past_covariates` 长度必须等于 `T`；
- `past_future_covariates` 长度必须等于 `T + H`，其未来部分只能包含起点时已经确定的日历/时段等信息；
- 未来真实结果只用于 `ForecastEvaluation`，不得写入 Snapshot 或 Forecast；
- 不把现有 Observation 的 `ts`、收盘语义和成交时机混为一谈；新产物显式记录所有时间字段。

## 6. 输入输出维度

内部规范统一使用二维数组，避免 N=1 时序出现一维/二维两个分支：

```text
target_values              float32 (N_target, T)
past_only_covariates       float32 (C_past, T)        首版 C_past=0
past_future_covariates     float32 (C_future, T + H)  首版 C_future=0
quantiles                  float32 (N_target, H, 9)
```

分位数固定为 0.1、0.2、…、0.9；`quantiles[..., 4]`（0-based）即 0.5，也就是 point forecast。首版输出 `(1, 72, 9)`，不重复保存一份 point。

约束：

- 每个请求只有一个规则时间栅格；不能直接把 15m 和 1h 的不同长度序列拼给 TimesFM。
- 首版 1h、无 15m。以后若同用两种周期，必须按明确规则对齐到同一栅格（如 15m 目标 + 只含已收盘信息的 1h 协变量），并作为新 spec 和新实验。
- 本地 3.0 上下文历史上限 15360；BigQuery 3.0 是 64–14336。由 ModelProfile 声明限制，InputSpec 校验。
- 总目标+协变量通道不超过 32；首版只使用 1 个目标。
- 缺失值不能靠模型插值掩盖；原始数据缺失时明确标记输入不可用并跳过，不用以后数据补过去。

## 7. 配置、权重与代码位置

```text
config/
  forecast_inputs/<spec_id>.yaml       # 数据配方，不含具体模型
  forecast_models/<profile_id>.yaml    # 模型/后端/权重/许可
  policies/                            # 下一阶段，不属 Forecast 层
src/pipeline/forecast/
  contract.py                          # schema、对象、哈希、序列化
  input.py                             # 点时张量/窗口构建
  backends/timesfm3.py                 # 唯一依赖 TimesFM API 的适配器
src/stages/forecast.py                 # CLI 与编排；可先生成 Snapshot，再按模型预测
.models/                               # 本地权重，gitignored
```

数据根下：

```text
<data_root>/forecast_input/<input_spec_id>/<ts>_<key>.json
<data_root>/forecast/<model_profile_id>/<ts>_<key>.json
```

不按 symbol 分 Forecast 目录：输入可以是多 symbol 目标，且同一预测要被多个 symbol 策略复用。Decision 仍按 symbol 存放。

第一版使用与现有仓库一致的不可变 JSON 文件。首版 1h 规模可接受；若以后 15m/全量批量导致体积过大，可在不改变逻辑 schema 的前提下把数值数组迁移到压缩数组 sidecar，元数据仍留 JSON。

## 8. 模型配置与可复现

模型绑定放到独立 profile，不在 ForecastInputSpec 里：

```yaml
schema: 1
id: timesfm3_mlx_research
provider: local_timesfm
repo_id: google/timesfm-3.0-pytorch
revision: 297aa8f81ab7e152fa70c00de64e2da596d50572
package_version: timesfm==3.0.2
backend: mlx
dtype: float32
weights_sha256: a7592b0a8432baee54483254e5647856911ce69e09d09a9bb65904b2d98f17da
max_context: 15360
quantiles: [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
usage_scope: research_only
```

- 权重不提交 Git；放 `.models/` 或受控目录，加载时校验 revision 和权重哈希。
- 离线/推理过程不自动下载或更新模型。训练与下载是单独的准备步骤。
- ML 依赖放隔离环境，交易主环境不 import 模型框架；adapter 只返回标准数组。
- 许可：TimesFM 3.0 权重是非商用、非生产许可。`research_only` 的 profile 必须被 live 绑定入口拒绝。生产需经授权的 BigQuery/其他服务或商业授权，并建立独立 profile。
- 模型升级只新增 profile 和 Forecast，不覆盖旧 profile / key / 旧 Forecast。新模型用同一 Snapshot 做对照。
- 模型身份包含 backend、dtype、package、revision、权重哈希；不同 backend 不假定预测等价，不共享 key。

## 9. 关键标识

```text
input_spec_hash   = H(完整 InputSpec 规范化内容, FORECAST_INPUT_VERSION)
input_hash        = H(实际 float32 输入数组、时间索引、变换结果)
input_key         = H("forecast_input", input_spec_hash, information_cutoff_ms, input_hash)
model_profile_hash= H(模型 profile 规范化内容，含权重哈希/后端/精度/推理参数)
forecast_key      = H("forecast", input_key, model_profile_hash, FORECAST_VERSION)
```

要求：

- 同一 spec、相同数据和信息截止时间得到同一 `input_key`；
- 同一 Snapshot、同一 model profile 得到同一 `forecast_key`；
- 相同输入可被多个模型生成各自 Forecast；
- 改 Policy 不生成新 Forecast；
- 改模型版本生成新 Forecast；
- `created_at` 不进入哈希；哈希算法用现有内容寻址设计（新键保留足够位数避免碰撞）；
- 缺文件可重建；文件存在但内容校验不符应报告完整性错误，不覆盖。

## 10. 不可变产物结构

### ForecastInputSnapshot

```json
{
  "schema": "forecast_input/v1",
  "key": "...",
  "spec": {"id": "btc_log_close_1h_t1024_h72_v1", "hash": "..."},
  "ts_ms": 1790000000000,
  "information_cutoff_ms": 1790003600000,
  "execution_earliest_ms": 1790003600000,
  "grid": {"interval": "1h", "context_bars": 1024, "horizon_steps": 72},
  "targets": [{
    "name": "btc_log_close",
    "transform": "ln_close_v1",
    "values": [10.1, "..."],
    "anchor": 10.5
  }],
  "past_covariates": [],
  "past_future_covariates": [],
  "input_hash": "...",
  "created_at": "..."
}
```

`anchor` 是最后已知的 log(close)，便于将未来预测值转为累计 log return；实际数值以 `values` 为准。

### Forecast

```json
{
  "schema": "forecast/v1",
  "key": "...",
  "input_key": "...",
  "ts_ms": 1790000000000,
  "information_cutoff_ms": 1790003600000,
  "input_spec": {"id": "...", "hash": "..."},
  "model_profile": {"id": "...", "hash": "..."},
  "targets": [{"name": "btc_log_close", "unit": "ln_price"}],
  "horizon": {"steps": 72, "step_ms": 3600000},
  "quantile_levels": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9],
  "quantiles": [[[10.5, "…9个数…"], "…共72行…"]],
  "created_at": "..."
}
```

Forecast 没有 side、confidence 决策语义、SL、TP、risk、order 等交易字段。

## 11. 质量验证方案

在 Policy / adapt / consume 以前即可完整做：

```text
ForecastInputSnapshot + ModelProfile → Forecast
                                           ↓
事后已实现的价格（仅 evaluator 读取）→ ForecastEvaluation
```

就 BTC 1h 而言：

- 共 17,756 根 1h bar（至 2026-12-22）；
- 扣除 T=1024 和 H=72 后，最多 16,661 个有完整输入/标签的历史起点；
- TimesFM 3.0 发布后的 2026-08-31 至 12-22 约 2,732 小时、113.8 天；
- 其中约 2,660 个起点有完整 72h 标签，约 113 个互不重叠的 24h 区块。

因此数据足够做第一轮质量验证，但重叠起点的 2,660 个样本不等于 2,660 个独立观测。主评估应以发布后的时段为主（来源未列加密行情）；发布前数据仅作诊断和压力测试，不能把历史回测包装成前向验证。

评估指标：

- 分位数 pinball loss / 近似 CRPS；
- q10–q90 的覆盖率、区间宽度/interval score；
- 1、4、24、48、72 步分别看，不只看最终点；
- 按波动 regime / 时间段分块，报告是否稳定；
- 基线：随机游走价格 + 经验残差分位数、EWMA/历史波动分位数、季节性朴素基线；
- 先定指标和判定门槛，再跑主评估，不根据结果调 T/H/协变量。若多试 spec，都计入试验账本。

**没有 Policy 时只能验证预测分布质量，不能验证扣费后的交易质量。** 这一判断通过后才进入下一阶段，否则停止，已获得足够有价值的信息。

## 12. 首步实现与验收

1. 建立 contract、InputSpec、ModelProfile、哈希/存储接口。
2. 先实现 FakeBackend；证明缓存、幂等、不可变、版本隔离、缺失处理和发布逻辑。
3. 实现 Step1 → ForecastInputSnapshot 的 1h BTC 单目标构建器；测试“cutoff 之后再改数据，输入/预测 key 不变”。
4. 接入本地 TimesFM 3.0 MLX adapter，确认输入 `(1,1024)`、输出 `(1,72,9)`；记录实际版本和耗时。
5. 写离线评估器并输出结果；**在进入 Policy 前停下来**。

本步验收：

- 相同 spec/input 的 key 稳定，重建复用；
- 旧产物不覆盖，改模型产生新 key；
- 漏未来泄漏测试通过；
- 无 OrderIntent、无 live 代码路径变化；
- 产生可用于评估的 Forecast 和报告。

## 13. 自审与评分

自审后已修正的设计：

- 将 input snapshot 与 model 分开，支持同输入多模型比较；
- 明确 timeframe 独立，不把“执行保持 15m”误解成“1h 质量可迁移到 15m”；
- 统一模型输入/输出二维数组，消除单/多目标分支；
- 显式区分 `ts`、信息可用时间和最早成交时间；
- Forecast 不叫 outcome，避免与 outcome_audit 混淆；
- 模型 profile 与 ForecastInputSpec 分离，模型升级不改输入 key。

**本阶段设计评分：9/10。**

不是 10 分的原因：

1. 预测质量尚未实证；再优雅的契约也不能保证 TimesFM 比朴素基线强。
2. 下一层尚未设计：9 个边际分位数不含完整联合路径，不能用它精确计算先碰 TP 还是 SL；H 之后如何退出也留在 Policy 阶段。
3. 首版 JSON 快照只适合 1h 规模，切换到 15m/全量批量时需要验证存储和 I/O，可能需要压缩 sidecar。
4. 本地 3.0 权重不能直接生产，正式生产的授权/托管路线尚未定。
5. 评估门槛需要实现基线后在跑主评估前写死，当前还不能声称统计上已验证。

达到 10 分的条件：首轮质量测评通过且可复现；一个独立 Policy 能在不读 TimesFM API 的情况下消费 Forecast；时间与存储规模有边界；有合法且明确的模型供应路线。

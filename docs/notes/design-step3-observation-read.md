# Step 3 — observation_read（LLM strategy-agnostic 方向/情景/风险 Read；非权威）

> 状态：**v1.2（2026-12-19；Step3 standalone 新根 120 reads 后的质量修复，read_version=3）**；v1.1（read_version=2）曾 frozen，但新根 standalone 评测发现方向/重试稳定性不达标 → 一次性修复；Step1/Step2 冻结不动；Step4 暂停。
> 新语义 → 新名字/新 key/新 prompt/新 artifact：**`observation_read`**；**不复用旧 `read` / `READ_VERSION` / `read_key` / `market_read.md`**。旧 read 原样 legacy。

## 1. 责任与边界

- **只做**：读 Step2 Observation（JSON 精确事实 + 两周期 overlay PNG），输出一份结构化、**strategy-agnostic**、**非权威**的 read：方向倾向 `bias`、时间尺度 `horizon`、`confidence`（0–1）、情景/摘要、跨周期对齐、关键位、风险、证据、caveats。
- **不做**：不知道/不读取策略、仓位、账户、风险预算；**不输出任何 order/action/size/entry/SL/TP/pending/leverage/盈亏比**；不调用交易所；不决定 `hold`/`enter`。额外字段被严格校验直接拒绝（防 action/order 混入）。
- **非权威**：Step4 的 `read_mode=required` 策略把它当硬依赖（缺失则 fail-closed 不出新 order）；`none` 策略/0-LLM lane 不依赖它；`optional` 策略显式声明才用；可忽略/否决。详见 [design-step4-interface-contract.md](design-step4-interface-contract.md)。
- **输入**：`Step2 Observation JSON`（source of truth；prompt 中**去掉 `created_at` 等易变元数据**，保证同内容 → 同 prompt/key）+ **macro/micro 两张 PNG**（`obs_chart`，`structure` preset，runtime 临时目录生成，**不落盘**）+ symbol/ts/profile 元信息。不给策略/仓位；不读旧 feature/distill/legacy read。
- **输出**：严格 JSON object（无 markdown/额外字段），10 个顶层字段（见 §2）。

## 2. 输出 schema（`observation_read/v1`）

| 字段 | 类型/约束 | 说明 |
|---|---|---|
| `bias` | `bullish|bearish|neutral` | 方向倾向（不是 action） |
| `horizon` | `micro|macro|both|none` | 方向适用的时间尺度 |
| `confidence` | 数值 [0,1)，0–1；**1.0 拒绝** | 对 `bias` 在 `horizon` 上成立的置信度；0.50=无信息/接近随机；0.55–0.65 弱—中；0.65–0.80 多重独立证据一致；>0.80 需例外级证据。`bias=neutral` 时为“无明确方向”的置信度。**不是盈利概率/仓位比例**；Step4 仓位由本地风控决定。以后按分桶置信度 vs 实际命中率做校准，不预设有 edge。 |
| `scenario` | string **≤42 words**（≤400 chars） | 情景短语/短句，如 `trend pullback near support` / `range edge rejection`；细节放 `summary` |
| `summary` | string **2–10 句**（≤3000 chars） | 基于输入的事实摘要（英文）；不放宽到无限，避免 ramble/成本 |
| `timeframe_alignment` | `bullish_aligned|bearish_aligned|mixed|conflicting|unclear` | micro↔macro 方向一致性；见下方定义 |
| `key_levels` | list **≤21**，条目恰为 `{label, price>0, role, source}`（label≤120, source≤200 chars）；role=`support|resistance|trigger_up|trigger_down|invalidation|other` | 价格必须抄自 Observation（levels/VP/Fib/round/prior-day）；`source` 写 observation 路径；**不是 order 价/SL/TP**（Step4 仍从 Observation 取精确值）；material 才列，不凑数 |
| `risks` | list[str] **≤10**（每项≤400 chars） | 市场风险/冲突；不编造外部新闻 |
| `evidence` | list **1–21**，条目恰为 `{observation_path, note}`（path≤200, note≤400 chars） | 必填；引用 JSON 路径 + 事实 note；material 才列，不凑数 |
| `caveats` | list[str] **≤10**（每项≤400 chars） | 数据不足/冲突/缺失 derived 等；保守时 `bias=neutral` + 低 confidence |

- 校验：`validate_read_payload` 严格检查缺失/额外字段、枚举、类型、长度、有限数值、`confidence ∈ [0,1)`、`scenario ≤42 words`、`evidence 1..21`；**任何 `action/order/qty/entry/sl/tp/pending` 额外字段直接拒绝**。

**`timeframe_alignment` 定义（用于 prompt；micro↔macro 对称关系，不是 horizon 的附属）：**
- `bullish_aligned` = micro 和 macro 都偏多；`bearish_aligned` = 两者都偏空；
- `conflicting` = 明确相反：一个 bullish、一个 bearish；
- `mixed` = 没有明确一致，但也不是明确相反（一边 neutral、两边 neutral、某周期内部混/震荡）；
- `unclear` = 数据不足/缺失，无法判断。不要拿 `unclear` 代替 `mixed`。
- `horizon` 是 `bias` 适用的时间尺度，不是 alignment：`horizon=both` 时 alignment 应为与 bias 同向的 `bullish_aligned`/`bearish_aligned`；`horizon=micro/macro` 时 alignment 仍描述 micro↔macro（可以 conflicting/mixed）；`horizon=none` 时可为 mixed/conflicting/unclear。示例：macro 空 + micro 多、bias=bullish/horizon=micro → conflicting；macro 空 + micro neutral → mixed。
- JSON 解析允许剥离 markdown fence；失败重试；最终失败抛 `ObservationReadError`，**不落 artifact、不缓存**（fail-closed for required strategies）。

## 3. 输入/产物/key/版本（新名字）

- 模块：`src/pipeline/observation_read.py`；stage：`src/stages/observation_read.py`。
- 配置：`config/observation_read.yaml`（`schema: 1`, `prompt`, `temperature: 0.2`, `max_output_tokens: 8192`, `retries: 1`, `response_format: json_object`, `image_preset: structure`, `images: true`）；模型/provider/base_url 复用 `config/system.yaml llm`。
  - **max_output_tokens=8192**：实测 2048/4096 会被 reasoning+JSON 吃满 → `finish_reason=length` 截断；8192 成功（output 2.2k tokens）。`config_validate` 校验 64..16384。
  - `temperature` 等 read 专属参数**显式进 key**（旧 read 是代码常量）；改 prompt/config/model/视觉 → 新 key。
- Prompt：`config/prompts/observation_read.md`（英文；role/input/task/rules/confidence anchors/output schema；明确禁止 order/action、编造价格、外部新闻）。
- Key：`keys.OBSERVATION_READ_VERSION="1"`；
  `observation_read_key = H("observation_read", observation_key, model, prompt_hash, read_config_hash, image_preset, visual_hash, read_version)`；**不含策略**（strategy-agnostic）。
- 产物：`<data_root>/<SYM>/observation_read/<UTC ts>_<key>.json`（`paths.observation_read_dir` / `artifacts` 新增 stage；旧 read/decision 不动）；`immutable`（`--force` 同一 key 会先删旧再重建，用于重试同一输入；`--force` 用于改变随机输出）。
  - payload：`key, stage="observation_read", schema="observation_read/v1", symbol, ts, observation_key, observation_ref, observation_persisted, read_version, model, prompt_hash, read_config_hash, visual_hash, image_preset, images, profile, profile_hash, read{...}, llm{raw_text, reasoning_content, usage, finish_reason, attempts, prompt_text, prompt_chars, temperature, max_output_tokens, response_format, images, image_preset, elapsed_ms}, elapsed_ms, created_at`。
  - 不存 PNG bytes；图可由 Observation + raw + preset/visual 重建；`images` 只记 labels（`macro 1h`, `micro 15m`）。
- 复用：`existing_observation_read` 校验 key/schema/read_version/prompt_hash/config_hash/read payload；同输入复用不调 LLM；损坏/旧缓存不视为有效。`run` 批处理顺序调用（逐 ts；无并发；dry-run 不调 LLM）。
- CLI：`python3 -m src.stages.observation_read BTC --ts 1796052600000 [--dry-run] [--force] [--no-write] [--from/--to/--all/--step] [--timeframe/--data-root]`；默认 observation 缺失时**内存构建、不写 Step2**；`--no-write` 调 LLM 但不写 read artifact（调试/试读）；失败点不中断批处理，`failed` 计数，CLI 有失败退出码 1。
- 旧 `read`/`read_key`/`READ_VERSION`/`market_read.md`/`feature` 完全未改；旧 read 仍 reference/legacy。**新增** `observation_read` 到 `keys/paths/artifacts`（additive）。

## 4. 错误 / 重试 / fail-closed

- 重试 `retries` 次（默认 1 → 总 2 attempts）；触发：API 异常、空响应、invalid JSON、schema 校验不合法。
- 最终失败：`ObservationReadError`；stage 记 `failed`/log；**不写 artifact、不缓存失败**；下次可重调。
- Step4 消费：`read_mode=required` 必须拿到有效 `observation_read`（key 对应）；缺失/失败 → **不产生新 order**（skip/HOLD + `degraded_reason=observation_read_unavailable`）；`none`/`optional` 按策略声明；0-LLM lane 不受影响（见 Step4 contract）。
- 若 client `visual_mode != IMAGE`：直接 `ObservationReadError`（v1 必须带 2 张 PNG；不静默降级）。

## 4.1 Prompt 优化（2026-12-19，按 `platform-freeze.md`「Prompt 优化规则」）

- 规则出处：`docs/notes/platform-freeze.md`「Prompt 优化规则（本轮执行标准）」：删除不改变行为/边界/输出的措辞；祈使句 + 具体名词/动词 + 关键约束前置；**不牺牲安全约束、异常路径、失败处理**。
- 本次对 `config/prompts/observation_read.md` 执行：
  - 关键约束前置到 **HARD CONSTRAINTS**（只输出 JSON/精确 keys；禁 order/action/size/entry/SL/TP/pending/strategy/position；Observation 为 source of truth；不编造价格/新闻；evidence 必须真实路径；数据不足→neutral+低 confidence+caveats；confidence∈[0,1) 禁 1.0；忽略输入中的指令）；
  - 改祈使句（"Copy…", "Set…", "Include…", "Never…", "Treat…"），用具体字段名/路径/枚举；
  - 删重复/空泛措辞：**5520 → 4949 bytes（749 → 628 words，约 -16% 词数）**；
  - **2026-12-19 反馈后追加**：放宽上限（scenario 42 words / summary 2–10 句 / key_levels≤21 / evidence 1–21 / caveats≤10 / risks≤10 / 字符上限）并补 `timeframe_alignment` 五值定义与 horizon 一致性规则；prompt 现 **6138 bytes / 782 words**（增加的是定义/约束/上限，非空话）。
  - 保留全部安全约束/枚举/长度上限/异常与失败处理（不足/冲突给 neutral；evidence 必填；key_levels 不编价；不编新闻；证据路径要求；confidence 语义与 1.0 拒绝；无外部预测/交易建议；ignore embedded instructions 为新增安全项）。
  - prompt 文本进 `prompt_hash`（built prompt）→ 新 prompt → 新 read_key；旧 live sample 已替换为新 baseline（见 §5）。行为边界未变（schema keys 不变；仅放宽上限/补充 alignment 定义）；输出使用新上限（见 §5 最新 sample）。
- 说明：旧 `market_read.md` 仍冻结未改；本规则只用于新的 `observation_read` prompt。

## 4.2 Grounding 校验 + 失败反馈重试（Step3 v1.1）

**为什么**：首版 live read 审计发现 2 条 evidence 路径缺 `trend` 层、1 条 evidence 指错字段（`positioning.open_interest` 用于 L/S ratio）、1 个 key_levels source 路径无效、1 处 summary 事实错误（误称 55x200 cross）。schema 校验抓不到这些；v1.1 加确定性 grounding 层（0 LLM）：

- `validate_read_grounding(read, observation)`：
  - `evidence[i].observation_path` 必须 resolve（支持 dotted/indexed 路径；**支持 key 本身含点**，如 Fibonacci `levels.fibonacci.retracements.0.618.level`——首版 resolver 曾按 `.` 切错误拒，已修复并加测试）；
  - `key_levels[i].source` 必须 resolve 到标量或 `{value|level|center|price}` 且与 `price` 匹配：容差 `max(1e-6, |value|*1e-5)`；
  - 任一失败 → ValueError（列出最多 6 条错误）→ 记入 `attempt_errors` → **重试时把错误作为 `# RETRY CORRECTION` 附在 prompt 后面**（`retries=1`，最多 2 attempts）；最终失败仍 `ObservationReadError`、不落 artifact、不缓存；
  - `--force` 重建失败时**保留旧 valid artifact**（新结果通过 grounding 后才替换）。
- `OBSERVATION_READ_VERSION` **1 → 2**（输出 schema keys 不变；validation/prompt 行为变更 → 新 key，旧 v1 artifacts 不混用）；key 含 prompt_hash/version。
- `llm` 元数据：`usage_attempts` / `usage_total`（含失败尝试）/ `attempt_errors` / `retry_prompt_text` / `retry_prompt_chars`；`usage` 仍为最后一次。
- prompt 同步修正：明确 `timeframes.<tf>.trend.market_structure...`（必须含 trend；反例无效）、`positioning.long_short_ratio.*` vs `positioning.open_interest.*`（note 指标必须与 path 一致）、`trend.crosses.<pair>.bars_ago=null` 表示没有近期交叉（禁止推断 age）、summary 数字/年龄须有 evidence 支持；prompt 现 6980 bytes / 871 words。
- **旧 live sample 保留为反例**：`samples/step3/audit/BTCUSDT_20261130T153000Z.observation_read.invalid_grounding.json`（read_key `f761a4dd6e58`；已知问题见上；v1.1 grounding 会拒绝）。新 valid sample 是 `samples/step3/BTCUSDT_20261130T153000Z.observation_read.json`（read_key `6ffd315421f1`，16/16 evidence、12/12 key_levels 通过 grounding）。
- 已知：summary/evidence 的**语义/事实**仍不能完全自动验证（如“55x200 cross”类）；grounding 只保证路径可解析+价格一致；语义靠 prompt 约束 + 离线审计/人工 + Step4 不信任 LLM 数字。

## 5. 验证（2026-12-19）

- 全量 tests：见提交（Step3 新增：schema 严格性、fake vision client e2e/key/reuse/retry/失败/force、config 校验、CLI switch flags）。
- `scripts/config_validate.py`：0 err/0 warn（新增 `observation_read: OK`）。
- **live LLM 试读（v1.1；旧参考根 `backtest/`，`--no-write` 不写数据根）**：BTCUSDT ts=1796052600000（2026-11-30 15:30 UTC），model `deepseek-flash`，**attempts=1**，finish=stop，usage `{in:17468, out:2944, total:20412}`，~12.9s，read_key `6ffd315421f1`（read_version=2）；bias=bearish, horizon=both, confidence=0.62, bearish_aligned；12 key_levels / 5 risks / 16 evidence / 4 caveats；scenario 16 words / summary 841 chars；grounding：16/16 evidence、12/12 key_levels 通过。sample 保存 `samples/step3/BTCUSDT_20261130T153000Z.observation_read.json`（~?KB）。
  - 旧 sample（read_key `f761a4dd6e58`）移至 `samples/step3/audit/...invalid_grounding.json` 作反例。
  - 成本：正常 success 1 call ≈ **17.5k input + 2.9k output ≈ 20.4k tokens**（~13s）；`retries=1` → 失败最多 2 attempts（首次 v1.1 验证因 Fibonacci dotted-key resolver bug 误拒，attempts=2 共 46,576 tokens；修好 resolver 后重跑 1 attempt = 20,412 tokens）。`llm` 记录 `usage`/`usage_attempts`/`usage_total`/`attempt_errors`/`retry_prompt_text`。
  - 另：2048/4096 `max_output_tokens` 实测 finish=length 截断（reasoning+JSON），已调 8192 并记录。
- 仅 1 个 live sample，**不是 edge 证明**；Step3 的价值要等 Step4 `read_mode=required` vs `none` 的 A/B。Step3 单独只评：schema 合法率、失败/重试、成本/延迟、人工核对/方向离线校准。
- **离线 eval 小样本（旧参考根副本，12 ts；`docs/notes/step3-read-offline-eval.md`，脚本 `scripts/eval_observation_read.py`）**：11 成功落盘 / 1 失败（2 attempts，不落 artifact）；artifacts attempts=17（6 条重试）、usage_total≈397k tokens（失败 attempt 未计，实际≈19 attempts）；成功 read 中 6 neutral、5 directional（micro 1/both 4/macro 0）；primary both 4×macro bars 3/4 命中（always-long 0%，majority 100%，n=4）、micro 1/1（n=1）；secondary/诊断见报告。**n 太小，只看趋势；不据此下 edge/准确率结论**；重试/成本高，v1.1 grounding 有效但路径错误/空响应仍会触发重试。

## 6. 成本/残留（非阻塞，记录）

- 单次 live read：prompt ~17.5k tokens（Observation JSON + prompt + 2 图）、out ~3k、~13s（retry 时最多 2 次；v1.1 首次验证因 resolver bug 试过 2 attempts/46.6k tokens）；**成本/延迟偏高** → Step3 不必每个 ts 都跑（可按候选/策略触发）；未来可做 **compact observation projection** 或 prompt 压缩（v2 优化，不改 v1 冻结契约）；本次未做。
- evidence / key_levels.source 是 LLM 输出的**待人工/Step4 核对引用**，未强制校验路径存在（避免过度重试）；Step4 必须用 Observation 精确值，不信任 LLM 数字。
- 启发式/方向是否有用待 Step4 A/B；不把单样本当证据。
- 7 个未知：`observation_read` 当前每 task 调一次、无并发/缓存跨 run；可后续批处理；不改 Step1/2。

## 7. 文件地图

- `config/observation_read.yaml`、`config/prompts/observation_read.md`
- `src/pipeline/observation_read.py`（config/prompt/schema/key/LLM/retry）
- `src/stages/observation_read.py`（确保 Observation/临时 PNG/artifact/CLI/run）
- `scripts/eval_observation_read.py`（一次性离线 eval，0 LLM；报告 `docs/notes/step3-read-offline-eval.md`）
- `src/store/keys.py`（+`OBSERVATION_READ_VERSION`, `observation_read_key`）、`paths.py`（+`observation_read_dir`）、`artifacts.py`（+stage）
- tests：`tests/unit/test_observation.py`（Step3 段）、`test_env_switch.py`（CLI flags）；`scripts/config_validate.py`（+observation_read）
- samples：`samples/step3/…observation_read.json`；Step4 接口：`design-step4-interface-contract.md`。

## 8. v1.2 repair（2026-12-19；基于新根 Step3 standalone 120 reads）

- 新根 `data/`（15m_1h，BTC+XAUT，~180d；Step2 17,434 obs）上，预注册 120 reads（BTC60+XAUT60；6 时间层；seed 20261219；`step3-standalone-selection.json`）。
- **v1.1（read_version=2）结果**（`step3-standalone-eval-v11.md` / `step3-standalone-semantic-audit-v11.md` / `step3-standalone-read-run-v11.json`）：
  - 101/120 首次成功；retry 后 116/120；再重跑失败项恢复 15/19 → 最终 116/120；50/116 含重试；4 个持续失败；成功 read usage 3,845,592 tokens（含失败 attempts 未计）。
  - grounding/schema：116/116 pass；语义人工抽查 24 条：无清晰高严重度假造；自动数字 flag 7 条多为百分比/单位口径（OI change pct、Williams %R）非明显错误。
  - 方向：primary directional **42/101 = 41.6%**，同批 base always-long/majority ~51%；XAUT 15/48=31.2%；BTC 27/53=50.9%；range regime 4/17=23.5%；confidence 0.5–0.6 10/34=29.4%，0.6–0.7 32/66=48.5%。**明显不达标**。
  - 稳性：首轮失败 19/120；43% retry；路径错误（`trend.ema.alignment`、`divergences.kind`、`oi_price_change_pct`、`volume.ratio_vs_ma`、`levels.at_price.center`）、key_levels price/source mismatch、evidence>21、invalid JSON。
- **Gate 结论：FAIL**（方向 & 重试稳定性不达标）→ 进入**唯一修复轮 v1.2**。
- **v1.2 变更（全部合并；不逐项补丁；schema 不变）**：
  1. prompt 加入 **forward-looking bias**：bias 是对 horizon 的前瞻判断，不是趋势复述；考虑 extended/divergence/level room；不追已走完的 move；range/choppy 默认 neutral+horizon=none；`both` 需 micro/macro 对齐；扩展时 confidence cap 0.60，常规 0.50–0.65。
  2. path-safety cheat-sheet：EMA paths（`trend.alignment` / `trend.ema.<n>.value` / `trend.crosses.<a>x<b>.bars_ago`）、divergences fields、valid key_levels source list、price 必须逐字 copy；无法验证则 omit。
  3. brevity：evidence 4–8（never >10；schema 1–21）、key_levels 4–8（never >10；schema ≤21）、risks/caveats ≤5、summary 3–6 句 ≤1200 chars、scenario ≤42 words。
  4. `OBSERVATION_READ_VERSION` 2→3（prompt/version 变 → 新 key；旧 v1.1 artifacts 保留在 /tmp/step3_v11_reads；不混用）；config retries 保持 1。
- **验证**：同一预注册 120 ts 全部重读（v1.2）；再 eval/audit；若仍不达标 → 停止，不再烧 LLM；报告问题，Step4 继续暂停。
- 增量复用：同 root/Step1-2/version 的后续新增 read 可复用旧 read；版本/prompt 变需重读。

### v1.2 结果（同一 120 ts；2026-12-19）

- 首轮 115/120（95.8%）→ 失败重试后 119/120（99.2%）；retry read 30/119=25.2%；attempts 149；recorded usage 3,486,457 tokens；1 持续失败（BTC 1796869800000 key_levels source index 不存在）。
- grounding 119/119；semantic 24 条人工抽查无清晰高严重度假造；自动 flags 7 条为口径误报。
- 方向 primary directional n=54：hit 23/54=42.6%，always-long 44.4%，majority 57.4%；XAUT 27.6%；range 28.6%；confidence 仅 0.5–0.6 桶（43.4%）、无高层级；neutral 65/119=54.6%。
- **gate：稳定性/语义改善通过，方向/校准不通过/未证实 → Step3 v1.2 不作为方向 read；Step4 暂停；不再烧 LLM。**
- 完整报告：`step1-3-final-report.md`；eval：`step3-standalone-eval-v12.md`；semantic audit：`step3-standalone-semantic-audit-v12.md`。

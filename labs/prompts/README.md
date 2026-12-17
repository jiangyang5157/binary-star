# labs/prompts — 实验 prompt（非生产）

这里放**实验/研究阶段**的 prompt；不参与生产 read/strategy/evolution，`src/` 里没有引用（只有 `scripts/` 下的 lab 脚本）。

| 文件 | 是什么 | 若采纳后的归属 |
|---|---|---|
| `strategy_master.md` | LLM-as-strategy **共享 master 契约**（输出 schema/action 语义/风险/费用/HOLD/JSON-only；与具体策略无关） | **框架/系统级** → `config/prompts/`（或共享 master 目录）；不是某策略的 prompt |
| `classifier_master.md` | LLM-as-classifier **共享 master 契约**（direction/template/thesis 输出合同/硬规则） | **框架/系统级** → `config/prompts/`；不是某策略的 prompt |
| `strategy_vp_structure.md` | **VP Structure 策略 brief**（怎么抓方向/模板/单子的策略思路；只服务于该策略） | **策略级** → `config/strategies/vp_structure/prompt.md`（若建该策略） |
| `classifier_brief_sniper.md` | **Sniper/VP 策略 brief**（给 classifier 的策略意图与模板偏好） | **策略级** → `config/strategies/<name>/prompt.md` |
| — | 全局 read 合同（生产） | `config/prompts/market_read.md` |
| — | 全局进化建议合同（生产） | `config/prompts/evolution_advice.md` |

> 四个实验 prompt 当前都放 `labs/prompts/`，是因为对应 LLM-as-strategy / classifier 方案**尚未被采纳**（pilot 失败/未接线）；不是把它们当系统级。`strategy_vp_structure.md` 明确是**策略级 brief**，不是系统 prompt。

**规则**（见 `docs/notes/config-architecture-review.md` / `design-single-strategy-overrides.md`）：
- 全局/系统 prompt 留 `config/prompts/`；
- 策略相关 prompt 放 `config/strategies/<name>/prompt.md`（随策略 bundle；`strategy_hash` 已支持 `prompt.md`）；
- profile 专属 read prompt 可选 `config/timeframes/<id>/prompt.md`（`read.prompt` 支持）；
- 实验 prompt 放 `labs/prompts/`；不留在全局 `config/prompts/`；
- per-symbol prompt 不做 free-text，只允许预注册 `prompt_variant`（后续）。

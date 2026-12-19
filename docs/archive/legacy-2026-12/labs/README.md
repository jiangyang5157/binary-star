# labs/prompts — 实验 prompt（非生产）

这里放**实验/研究阶段**的 prompt；不参与生产 read/strategy/evolution，`src/` 里没有引用（只有 `scripts/` 下的 lab 脚本）。

| 文件 | 是什么 | 若采纳后的归属 |
|---|---|---|
| `strategy_master.md` | LLM-as-strategy **共享 master 契约**（输出 schema/action 语义/风险/费用/HOLD/JSON-only；与具体策略无关） | **框架/系统级** → `config/prompts/`（或共享 master 目录）；不是某策略的 prompt |
| `classifier_master.md` | LLM-as-classifier **共享 master 契约**（direction/template/thesis 输出合同/硬规则） | **框架/系统级** → `config/prompts/`；不是某策略的 prompt |
| `strategy_vp_structure.md` | **VP Structure 策略 brief**（怎么抓方向/模板/单子；只服务该策略） | **策略级** → `config/strategies/vp_structure/prompt.md`（若建该策略） |
| `classifier_brief_sniper.md` | **Sniper/VP 策略 brief**（给 classifier 的策略意图与模板偏好） | **策略级** → `config/strategies/<name>/prompt.md` |
| `market_read_v2_proposed.md` | **提案**：按「硬约束优先/祈使句/可执行」重写的 market_read；**未启用** | 启用会改 `prompt_hash`/`read_key` → 使现有 reads 失效；需 bump `READ_VERSION` 并重读（预算+验证）；冻结期不启用 |
| — | 全局 read 合同（生产，冻结期不改） | `config/prompts/market_read.md` |
| — | 全局进化建议合同（生产；已按新规则优化，不进 read/decision key） | `config/prompts/evolution_advice.md` |

> 四个实验 prompt 当前都放 `labs/prompts/`，因为对应 LLM-as-strategy / classifier 方案**尚未被采纳**（pilot 失败/未接线）；不是把它们当系统级。`strategy_vp_structure.md` 明确是**策略级 brief**，不是系统 prompt。
> 生产 `config/prompts/market_read.md` 在冻结期不改（prompt 文本进 read_key；修改=全量旧 read 失效）；优化稿见 `market_read_v2_proposed.md`，解冻后按 `READ_VERSION` 迁移流程评估。

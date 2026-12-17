# labs/prompts — 实验 prompt（非生产）

这里放**实验/研究阶段**的 prompt；不参与生产 read/strategy/evolution，`src/` 里没有引用（只有 `scripts/` 下的 lab 脚本）。

| 文件 | 用途 | 归属 |
|---|---|---|
| `classifier_master.md` + `classifier_brief_sniper.md` | LLM-as-classifier 薄 pilot（stage3，Sniper gate WAKE 才调） | 实验；若采纳 → 迁移到 `config/strategies/<name>/prompt.md` |
| `strategy_master.md` + `strategy_vp_structure.md` | LLM-as-strategy 薄 pilot（LLM 直出订单；已验证失败） | 实验；若采纳 → 迁移到策略 bundle |
| — | 全局 read 合同 | `config/prompts/market_read.md`（生产） |
| — | 全局进化建议合同 | `config/prompts/evolution_advice.md`（生产） |

**规则**（见 `docs/notes/config-architecture-review.md` / `design-single-strategy-overrides.md`）：
- 全局/系统 prompt 留 `config/prompts/`；
- 策略相关 prompt 放 `config/strategies/<name>/prompt.md`（随策略 bundle；`strategy_hash` 已支持 `prompt.md`）；
- profile 专属 read prompt 可选 `config/timeframes/<id>/prompt.md`（`read.prompt` 支持）；
- 实验 prompt 放 `labs/prompts/`；不留在全局 `config/prompts/`；
- per-symbol prompt 不做 free-text，只允许预注册 `prompt_variant`（后续）。

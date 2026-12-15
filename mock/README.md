# `mock/` — 数据根样例（设计评审用）

这是**最终数据架构**的一份样例数据根：和 `data/` 同构（`data.root` 可以指到 `mock/`），
用来在实现之前**用文件看设计**（目录、文件名、key、字段、上下游关系）。

> 数值/价格/因果是**示意**的（不是真实回测）；窗口和 payload 为了可读性缩过（见下「mock 的缩小」）。
> 真正的 key 公式与版本口径见下，实现时以 `src/...` 的 key 模块为准。

## 树

```
mock/
├─ logs/app.jsonl                      # 统一日志（component=stage；level；run_id；symbol）
├─ XAUTUSDT/
│  ├─ manifest.json                    # {schema, symbol, timeframes, default_grid_step, created_at}
│  ├─ history/
│  │  ├─ 15m.jsonl  1h.jsonl           # 1 raw klines（append-only；已收 bar 不可变）
│  │  └─ derived/{open_interest,long_short_ratio,funding_rate,liquidations}.jsonl   # raw derived
│  ├─ feature/<ts>_<key>.json          # 2
│  ├─ read/<ts>_<key>.json             # 3
│  ├─ decision/<ts>_<key>.json         # 4  (= session：1–4 的链)
│  ├─ audit/<ts>_<key>.json            # 6  （只 resolved；hold/open 不落盘）
│  ├─ patch/20261215_120000.json       # 7  进化报告 + patch + 引用
│  └─ live/                            # 5  运行态（唯一 mutable）
│     ├─ loop_state.json
│     └─ trades.jsonl                  #    真实成交/退出（引用 decision key）
└─ BTCUSDT/                            # 第二个 symbol（极小样例：1 个 hold 决策）
```

## 4 个决策点（XAUTUSDT）——看一条链怎么往下走

| ts (UTC) | feature | read | decision | audit | 情况 |
|---|---|---|---|---|---|
| 20261214T010000Z | `9bcc2371a5fc` | `11dc3deac1bd` | `36b8b4a18b8e` | — | **HOLD**：没有 order → 不写 audit |
| 20261214T020000Z | `9006ecdf5d81` | `d75bb876171f` | `1f2e4690d6d7` | `04503cc217a2` | order → 成交 → **TP**（resolved → audit） |
| 20261214T030000Z | `6ba5ce508506` | `cd2033cccab5` | `734bdba6346f` | — | order → 已成交、还没碰 TP/SL → **open**（不落盘，按需派生） |
| 20261214T040000Z | `e4f8106c57f8` | `8a6f268b65f4` | `1e823dc089c5` | `5e89ce1d8803` | order → 限价没等到成交 → **no_fill**（resolved → audit） |

链是**内容寻址**的：`decision.key` 里含 `read.key`，`read.key` 含 `feature.key`，`feature.key` 含窗口 hash；
`audit.key` 含 `decision.key`；`patch.selection.audit_keys` 引用 audit；`live/trades.jsonl` 引用 `decision_key`。
→ 从任意一个文件能**往回追溯**到 raw 窗口、往前**追到** audit/patch。

## key 公式（canonical）

```python
H(*parts)   = sha256( json.dumps(parts, sort_keys=True, ensure_ascii=False,
                                 separators=(",", ":")) )[:12]
canon_hash(obj) = sha256( canonical JSON(obj) )[:12]      # 配置对象用
```

| 产物 | key | 说明 |
|---|---|---|
| feature | `H("feature", symbol, ts, klines_hash, derived_hash, distill_version)` | `klines_hash = H("klines", {micro: 窗口bars, macro: 窗口bars})`；`derived_hash = H("derived", 窗口内 derived 摘要)`；`distill_version = f"{DISTILL_VERSION}-{canon_hash(distill.yaml)}"` |
| read | `H("read", feature_key, model, prompt_hash, visual_hash, read_version)` | `prompt_hash = canon_hash(prompt 文本)`；`visual_hash = canon_hash(visual.yaml)`；`read_version` = 显式常量 |
| decision | `H("decision", read_key, strategy_versions, decision_version)` | `strategy_versions = {name: strategy_hash(name)}`（AST + 配置 hash）；`decision_version` = 显式常量 |
| audit | `H("audit", decision_key, exit_policy_hash, audit_version)` | `exit_policy_hash = canon_hash(解析后的 exit_policy)`；**只在 resolved 时写**，key 里没有 forward_end |
| patch | 文件名 = `<run_id>.json` | 不是内容寻址（进化是一次 run）；`selection` 引用 audit/decision keys |

`ts` = 决策 bar 的 `open_time`（ms）；文件名前缀 = UTC `YYYYMMDDTHHMMSSZ`（可排序、可浏览）。

**版本口径**：`config 的 canonical hash`（自动）+ `显式 stage version 常量`（`DISTILL_VERSION` / `READ_VERSION` / `DECISION_VERSION` / `AUDIT_VERSION` / `EVOLVE_VERSION`；行为变了才 bump）。
→ 改配置自动产生新 key；纯代码重构不误伤数据；改策略 → 新 decision（便宜，不触发 LLM）；改 exit → 新 audit（不触发 LLM）；改 prompt/图/模型 → 新 read（预期）。

## 各文件字段（看这些 json 即可）

- `feature`：`{key, stage, symbol, ts, window:{macro_bars,micro_bars,klines_hash,derived_hash,start_ms,end_ms}, distill_version, features:{macro,micro,regime,derived}, created_at}`
- `read`：`{key, stage, symbol, ts, feature_key, feature_ref, read:{macro,micro,macro_confidence,reasoning}, model, prompt_hash, visual_hash, read_version, elapsed_ms, created_at}`
- `decision`：`{key, stage, symbol, ts, read_key, feature_key, read_ref, feature_ref, strategies, decision_version, actions:[{strategy_id,strategy_version,hold,direction,order,reference_price,reason}], chosen:{…,order}|null, created_at}`
- `audit`：`{key, stage, symbol, ts, decision_key, decision_ref, exit_policy_hash, audit_version, outcome:{filled,exit_reason,entry_price,exit_price,pnl_r,bars_to_fill,bars_held,mae_r,mfe_r}, forward:{start_ms,end_ms}, resolved:true, created_at}`
- `patch`：`{run_id, stage, symbol, strategy, created_at, evolve_version, selection:{audit_keys, decision_keys, filter, versions}, split, baseline:{train,test}, candidates:[…], chosen, test_result, accepted, reason, patch:{config diff}, applied}`
- `manifest`：`{schema, symbol, timeframes, default_grid_step, created_at}`（**无 anchor / 无 warmup**：网格 = UTC epoch 对齐 + 窗口满；step 是默认网格，驱动可覆盖；timeframes 用于校验 config 没被改坏）
- `live/loop_state.json`：当前 loop 状态（running/dry_run/position/last_decision/events）
- `live/trades.jsonl`：真实成交/退出（`decision_key` 引用；**与 audit 的模拟结果可不同**——样例里 audit exit 3628.0/+2.04R，真实 exit 3627.9/+1.98R）
- `logs/app.jsonl`：`{ts, level(info|warn|error), component(server|history|feature|read|decision|audit|patch|live), event, symbol?, run_id?, …}`；样例含 `history/start|done`、`read/call`、`audit/outcome`、`audit/pending`、`patch/start|done`、`live/enter|fill|exit`、`live/entry_timeout`(warn)、`read/error`(error)

## 语义要点

- **网格**：`ts % (step·micro) == 0`（UTC epoch 对齐）+ **特征窗口已满**（history 覆盖窗口）+ derived 可用。回填只会**在更早处新增**合法 ts；已有 ts 的 feature（有界窗口）不变 → 老 read 复用；网格相位永不漂移，所以不需要 anchor。
- **audit**：只有「有 order」的 decision 才有 audit；**resolved（tp/sl/no_fill）才落盘**；`hold` 不写；`open` 不写（按需派生）。**1（有 order 的）decision : 1 audit**，幂等（已存在即 skip）。
- **live / backtest 统一**：decision 不写 `source`（同一 read+策略版本 = 同一 decision）；"真实成交" 在 `live/trades.jsonl`（引用 decision key）；"谁/何时跑的" 在 logs（`run_id`）+ `live/loop_state.json`。
- **logs**：统一在根 `logs/app.jsonl`，component = stage；批量 run 用 `run_id` 串；面板按 level/symbol/component 过滤。
- **git**：`data/` ignore（本地）；`mock/` 跟踪（样例 + 将来测试 fixture）。`read/` 是唯一贵的产物 → 备份（见 docs）。

## mock 的缩小（与生产不同，仅为了可读）

| 项 | mock | 生产 |
|---|---|---|
| 特征窗口 | `micro=4`, `macro=2` | `micro=240`, `macro=336`（warmup = 14 天） |
| feature payload | 精简（少量指标/regime 字段） | 完整 `FeaturePack`（由 `distill()` 产出） |
| 历史长度 | 28 micro / 7 macro bars | 数周 |
| 版本常量 | `…_VERSION="1"` | 由代码定义（+ config hash） |
| 数值/价格/因果 | 示意 | 真实 |

> 实现完成后，把 `data.root` 指到 `mock/`（`BINARY_STAR_DATA_ROOT=mock`）即可用真实代码读这套样例。

# Storage 数据 SOP（历史数据 + LLM reads 的添加与维护）

> 适用对象：`data/prod/<SYMBOL>/` 下的回测/策略数据集。
> **核心原则**：durable 数据只在**尾部追加**，且回测窗口起点被冻结在
> `reads/_window.json`，所以**追加新数据只会新增决策点，不会让已有 reads 失联**。
> live 和 backtest 是同一个动作（run against ts）：live 的 read 也写进 `reads/`，
> 与 backtest 共享同一份数据集，同一特征只调一次 LLM。
> live 的决策点不在回测网格上 → 登记在 `reads/_live.jsonl`（sidecar），
> `dataset.load_dataset` 把它与网格合并展示；网格清单/窗口锚（`_decisions.json`/`_window.json`）只由 `llm_compare` 写。

## 1. 目录职责

| 路径 | 性质 | 说明 |
|---|---|---|
| `history/{1h,15m}.jsonl` | durable（git 跟踪） | 本地历史 K 线，只增不减 |
| `reads/*.json` | durable（git 跟踪） | 决策数据集：LLM read（live + backtest 都写，按特征 hash 去重） |
| `reads/_decisions.json` | durable | 决策点清单（index/timestamp/features），自包含 |
| `reads/_window.json` | durable | **冻结的回测窗口起点**（start_ms），不可删 |
| `reads/_live.jsonl` | durable（sidecar） | **live（网格外）决策登记**：`{key, ts, run_id, chosen}`；`load_dataset` = 网格 ∪ live（同 key 网格优先；live 无 audit outcome）。**不写 `_decisions.json`/`_window.json`** |
| `backtest/cache/features/` | 缓存（git 忽略） | 特征缓存，8s 可重建 |
| `backtest/analysis/<run>/` | 混合 | `summary.json` 跟踪、`report.json` 忽略 |
| `audit/outcomes.jsonl` | **派生（忽略）** | 每条决策的 outcome（1:1，按 features+策略版本+exit+规则版本(v2)+fill_window 去重，可增量；`fwd`/`resolved`/`open` 未决语义） |
| `audit/<run>/audit.json` | **派生（忽略）** | 汇总报告（由 outcomes 派生），不跟踪避免膨胀 |
| `runs/<run_id>/` | **transient（忽略）** | live run 的快照 + 最近决策（裁剪到 runs_keep），不是决策历史 |
| `evolution/<run>/evolution.json` | **durable（跟踪）** | 进化决策记录（提议/采纳/拒绝），不可重算 |

## 2. 首次初始化（新标的）

```bash
# 1) 建 history/（拉 30 天）
python3 -m src.backtest.history BTC --days 30

# 2) 建 reads/（首次全量，约 495 次 LLM 调用，~$0.9 / ~25 分钟）
python3 -m src.backtest.llm_compare BTC --strategies vp_trend,vp_range --stride 1 --all

# 3) 出分析
python3 -m src.backtest.analyze BTC --strategies vp_trend,vp_range --all
```

## 3. 日常/每周增量（核心 SOP）

```bash
# 1) 追加新 K 线（增量，只拉尾部）
python3 -m src.backtest.history XAUT

# 2) 为新决策点生成 reads（已有 reads 自动复用，只为"新增的"付费）
python3 -m src.backtest.llm_compare XAUT --strategies vp_trend,vp_range --stride 1 --all

# 3) 刷新分析
python3 -m src.backtest.analyze XAUT --strategies vp_trend,vp_range --all
```

- 第 2 步内部：对每个决策点按 `hash(features)` 查 read 缓存；命中则跳过，**零成本**；
  只有新增决策点（新数据带来的尾部点）才会真正调用 LLM。
- 成本：每个新决策点 ~$0.002（DeepSeek，约 5.7K prompt tokens）。

## 4. 冻结窗口（非常重要）

`reads/_window.json` 固定了回测窗口起点：

```json
{"start_ms": 1794624300000, "first_index": 900}
```

- **不要删除或修改它**——删了/改了，所有已有 reads 会因为窗口起点变化而失联；
- 追加数据只影响窗口**末尾**，已有决策点的特征（从原起点到该点的前缀）不变；
- 若确实要换窗口（例如拉更长历史），必须**全量重生成 reads**（见 §6）。

## 5. 成本与校验

| 操作 | 成本 |
|---|---|
| 追加 K 线 | 0（公开 API） |
| 新增 1 个决策点 | ~$0.002 |
| 复用已有 reads | 0 |
| 特征缓存重建 | ~8s |
| 回测/扫描 | 秒级 |

校验覆盖率（应接近 100%）：

```bash
python3 -m src.backtest.analyze XAUT --strategies vp_trend,vp_range --all
# 输出首行 coverage: 100.0%
```

## 6. 故障恢复

| 场景 | 恢复方式 |
|---|---|
| `reads/` 丢失 | `llm_compare ... --all` 全量重生成（~$0.9） |
| `_window.json` 丢失 | 从 `reads/_decisions.json` **第一条**的 timestamp 反推：<br>`start_ms = timestamp - index * 15m_ms`，写回 `_window.json` |
| 特征缓存丢失 | 无需处理，下次运行自动重建（8s） |
| 想换更长窗口 | 删 `reads/` + `_window.json`，用更大的 `--days` 重新初始化 |

## 7. 不要做的事

- ❌ 删除 `reads/`、`_window.json`、`_decisions.json`（昂贵/关键）；
- ❌ 修改 `_window.json` 里的 `start_ms`（会让全部 reads 失联）；
- ❌ 在已有数据集上把 `--all` 换成 `--days 30`（窗口会滑动）；
- ✅ 只追加、不改历史；新标的按 §2 初始化。

# 数据 SOP — 内容寻址的分层数据根（`data/`）

> 适用对象：`data/<SYMBOL>/` 下的全部数据产物 + 根 `data/logs/app.jsonl`。
> 样例数据根（含 key 链与字段，本地生成：`python3 scripts/build_mock.py` → `mock/`）：`mock/README.md`；key 公式源码：[`src/store/keys.py`](../src/store/keys.py)；
> 读写/合并：[`src/store/history.py`](../src/store/history.py) / [`src/store/artifacts.py`](../src/store/artifacts.py)。

## 0. 核心原则

1. **分层产物，上层只消费下层**：`history(raw)` → `feature` → `read` → `decision` → `audit` → `patch`；live 运行态单独在 `live/`。
   - 每一层的输入都能从下一层还原；**每层 key 都含"输入 + 版本"**（内容寻址）：同样的输入+版本 → 同一个 key → 天然去重、幂等、可复算。
2. **有界窗口，无前视**：`feature(ts)` 只依赖决策时刻（`ts + micro` 收盘）之前的最近 N 根已收盘 bar + derived：
   - micro 窗口 = `open_time ≤ ts` 的最近 `micro_bars` 根（含决策 bar 本身）；
   - macro 窗口 = `open_time + 1h ≤ ts + 15m` 的最近 `macro_bars` 根（**只含已收盘 macro bar**）；
   - 窗口大小在 `config/distill.yaml → window`（当前 `macro 336 / micro 240`）。
   → 现有 ts 的 feature 不会被追加/回填改变；回填只在**更早处新增**合法 ts；老 read 继续复用。
3. **live = backtest**：同一个 `run_one(symbol, ts)`（1→4）；决策不写 `source`（同一 read+策略版本 = 同一 decision）。
   真实成交/退出写在 `live/trades.jsonl`（引用 `decision_key`）；"谁/何时跑的"在 logs（`run_id`）+ `live/loop_state.json`。
4. **audit 只落已定结果（resolved）**：`hold` 不写；成交未碰 TP/SL（`open`）不写；forward 数据不够（`pending`）不写。
   只有 `tp` / `sl` / `no_fill`（且 `no_fill` 必须 `fill_window` 已走完）才写 `audit/<ts>_<key>.json`。
   → **1（有 order 的）decision : 1 audit**；`open`/`pending` 按需派生（重跑 audit 即可，幂等）。
5. **产物不可变**：已存在的 artifact 不被覆盖（重算 = 新 key）。raw history 的已收盘 bar first-write-wins。
6. **唯一 mutable = `live/`**（运行态）。

## 1. 目录职责

| 路径 | 性质 | 说明 |
|---|---|---|
| `logs/app.jsonl` | 运行日志（忽略） | 统一结构化日志；`component` = stage（`history/feature/read/decision/audit/patch`）+ `live/server/job`；10MB 轮转 |
| `<SYMBOL>/manifest.json` | durable | `{schema, symbol, timeframes, default_grid_step, created_at}`；无 anchor、无 warmup |
| `history/{interval}.jsonl` | raw（忽略，可重拉） | klines，append-only；只存**已收盘** bar；`open_time` 去重 |
| `history/derived/*.jsonl` | raw（忽略，可重拉） | `open_interest` / `long_short_ratio` / `funding_rate` / `liquidations`；`ts` 去重 |
| `feature/<ts>_<key>.json` | 可重建（便宜） | 蒸馏产物（有界窗口 + `distill_version`）；`window` 记录 hash/bar 数 |
| `read/<ts>_<key>.json` | **durable（唯一贵产物）** | LLM 读盘；key 覆盖 `feature_key + model + prompt_hash + visual_hash + READ_VERSION`；另记 `distill_version`（数据集新鲜度检查用） |
| `decision/<ts>_<key>.json` | 可重建（零 LLM） | read + 策略组 → actions + chosen；**= session**（1–4 的链） |
| `audit/<ts>_<key>.json` | 可重建（零 LLM） | resolved 的模拟结果 + `forward`；key 含 `exit_policy_hash + AUDIT_VERSION` |
| `patch/<run_id>.json` | durable（记录） | 进化报告：`mode/grid_source/grid/exit_grid` + `selection`（used/skipped_stale/skipped_window/train/test/门槛/exit hash/versions）+ baseline/candidates（含 `source`：grid/llm_grid/llm_candidate）/chosen/chosen_source/test_result/accepted/fragile/reason/patch/`applied`（old→new、文件、新 hash）+ `proposal`（LLM 模式：diagnosis/grid/grid_notes/rejected/model/prompt_hash/evidence_hash/advice_ref） |
| `advice/<run_id>.json` | durable（记录） | LLM 复盘提议原始记录：prompt_text、raw_response、parsed、validated（校验后网格/候选/被拒）、model、prompt_hash、evidence_hash、selection keys、thresholds；**不进 patch 列表** |
| `live/loop_state.json` | 运行态 | live loop 当前状态（running/dry_run/position/last_decision/events） |
| `live/trades.jsonl` | durable（真实成交） | 平仓交易（引用 `decision_key`）；与 audit 模拟可不同 |

**git**：`data/` 整体忽略（本地数据）；`mock/` 跟踪（设计样例 + 测试 fixture）。`read/` 是唯一**花钱**的产物 → 备份（见 §5）。

**配置（进化白名单/写回目标）**：
- `config/strategies/<name>/schema.yaml`：该策略可调参数白名单/类型/域/语义 + `why`（域的依据；防呆护栏，非统计证明；网格校验 + LLM 提议 + UI 文案共用；`enabled`/`allowed_macro` 不参与）；
- `config/exit_policy_schema.yaml`：exit 可调参数白名单（`breakeven_r` / `trail_start_r` / `trail_distance_r`；`partial_tp` 不参与 v1）；
- `config/prompts/evolution_advice.md`：LLM 提议的任务/协议/输出契约（改它不影响 read 的 prompt_hash）；
- 写回作用域：策略参数 → `config/strategies/<name>/symbols/<SYMBOL>.yaml`（**仅该 symbol**；生效值 = `config.yaml` 全局默认 ⊕ 该覆盖；global 默认不改）；exit 覆盖 → `config/symbols/<SYMBOL>.yaml` 的 `exit_policy`（**仅该 symbol**；生效值 = `execution.yaml` 全局默认 ⊕ 该覆盖）。

## 2. 初始化（新标的）

```bash
# 1) raw history（klines + derived；默认回补 30 天；可重复跑，只补缺的）
python3 -m src.stages.history BTC --days 30

# 2) 先看 read 会调多少次 LLM（有 API key 时）
python3 -m src.stages.read BTC --all --dry-run

# 3) 跑 1→4（feature → read(LLM) → decision）；已有 read 自动复用
python3 -m src.stages.run BTC --all

# 4) audit（只写 resolved；可反复跑，幂等）
python3 -m src.stages.audit BTC --all

# 5) 看结果（dashboard）
python3 -m src.dashboard.server --port 8090      # http://127.0.0.1:8090
```

> `run/read/decision/audit` 都支持 `--ts`（单点）、`--from/--to`、`--all`、`--step N`（默认取 manifest 的 `default_grid_step`）。

## 3. 日常 / 每周增量（核心 SOP）

```bash
python3 -m src.stages.history XAUT                 # 1) 补 raw（尾部增量 + derived，只拉缺的）
python3 -m src.stages.read XAUT --from <上次最后 ts> --dry-run   # 2) 先看会调几次 LLM（成本）
python3 -m src.stages.read XAUT --from <上次最后 ts>            #    补 read（已有 read 自动复用）
python3 -m src.stages.decision XAUT --from <上次最后 ts>        # 3) 新 read → 新 decision（零 LLM）
python3 -m src.stages.audit XAUT --all                          # 4) 刷新 audit（幂等；只补 resolved）
```

- **派生（derived）自动补齐**：`ensure_history` 会检查 OI/LS/funding 是否覆盖 `max(start, wall_now−29.4d) .. end`；缺前段（向前回填 raw，如 43 天）或缺最新段（新 ts）→ 补拉并合并（OI/LS 交易所只保留 ~30 天，30 天整 `startTime` 会被拒 → 取 29.4 天）。**回溯基准用真实当前时间 `wall_now`（不是 `end_ms`）**：`run` 对历史 ts 逐点 ensure 时 `end_ms=ts`，若拿 ts 当"现在"会请求早于 30 天的 `startTime` → 400 -1130 + 每点重试（已修）。**派生变了 → 受影响 ts 的 feature/read key 会变 → 那些 ts 需要重读**（仅最新段受影响：如 XAUT 9 条、BTC 7 条）。
- **成本**：只有 `read` 花钱（每新决策点 ~$0.002，DeepSeek）；改策略/exit 后的 decision/audit 是零 LLM 重算；命中已有 key 的产物零成本复用。
- **单点**（live 或手动）：`python3 -m src.stages.run XAUT --ts now`（= 最后一根已收盘 micro bar；`--audit` 可顺带审计）。

## 4. 网格与窗口

- **网格**：`ts % (step·micro) == 0`（UTC epoch 对齐）+ 特征窗口满 + 必要 derived（OI/LS/funding，若历史里有）在 ts 之前可用；`step = manifest.default_grid_step`（默认 4 = 每小时），驱动可 `--step` 覆盖。**多网格可共存**（产物按 ts 存）。
- **窗口**：`distill.yaml → window: {macro_bars: 336, micro_bars: 240}`；`system.yaml → timeframes.*.limit` 与之保持一致（取数上限）。micro 必须 ≥ 240（EMA200 需要 >200 根）。
- **"窗口满"以已收盘为准**：生产 240/336 下，至少 336 根已收盘 macro bar → 第一个合法点约在 raw history 起点后 **14 天**。
- 换窗口/指标/阈值 = 改 `distill.yaml` → `distill_version` 变 → **新 feature → 新 read（会重调 LLM）**；旧产物保留。改前先想好成本。
- 修改 `timeframes`（1h/15m）会与 manifest 不一致 → 代码报 `ManifestMismatch`：**换周期请新建数据根**（或显式重建 manifest）。

## 5. 版本、成本与备份

**版本 = 配置 canonical hash（自动）+ 显式 stage version 常量**（`DISTILL_VERSION` / `READ_VERSION` / `DECISION_VERSION` / `AUDIT_VERSION` / `EVOLVE_VERSION`，行为变了才 bump）：

| 改动 | 后果 |
|---|---|
| 改 `distill.yaml`（窗口/指标/阈值） | 新 `distill_version` → 新 feature → **新 read（LLM）** |
| 改 prompt / `visual.yaml` / 模型 | 新 `read key` → **新 read（LLM）**；feature 复用 |
| 改策略代码/配置 | 新 `strategy_versions` → 新 decision（**零 LLM**，复用 read）→ 新 audit（零 LLM） |
| 改 `exit_policy`（execution/symbols） | 新 `exit_policy_hash` → 新 audit（**零 LLM**） |
| 改 `src/stages` 行为（模拟/解析等） | bump 对应 `*_VERSION` |

**备份**（`data/` 被 git 忽略）：
- 必留：`<SYMBOL>/read/`（唯一不可免费重算）+ `<SYMBOL>/patch/`（进化记录）+ `<SYMBOL>/advice/`（LLM 提议原始记录，可选）+ `logs/`；
- 可重拉/可重算：`history/`（公开 API 重拉）、`feature/`、`decision/`、`audit/`（零 LLM 重算）。
- 建议：`rsync -a data/ /path/to/backup/data/` 或只备份 `data/*/read data/*/patch data/logs`。

## 6. 故障恢复

| 场景 | 恢复方式 |
|---|---|
| `read/` 丢失 | `python3 -m src.stages.read XAUT --all` 全量重调 LLM（先 `--dry-run` 看调用数） |
| `feature/` 丢失 | `python3 -m src.stages.feature XAUT --all`（便宜、可重算）；read 仍在（key 不变） |
| `decision/` 或 `audit/` 丢失 | `python3 -m src.stages.decision XAUT --all` / `src.stages.audit XAUT --all`（零 LLM） |
| `history/` 丢失 | `python3 -m src.stages.history XAUT --days 30` 重拉（历史越长越慢） |
| 改 `distill.yaml` 后想回滚 | 改回去 → `distill_version` 回到旧值 → 旧 feature/read 自动重新命中（不用删） |
| 改 `exit_policy` 后想对比 | 改回去再跑 `audit` → 旧 key 自动命中 |
| 网格阶段报 `ManifestMismatch` | 换周期需新建数据根；或确认 manifest 与 config 后手工修正/重建 manifest |
| `audit` 大量 pending | forward 数据不够：先 `src.stages.history SYMBOL` 补齐；`open` 是正常未决（等后续 bar） |

## 7. 不要做的事

- ❌ 手工改 `read/`、`decision/`、`audit/` 的 key 或内容（key 是输入寻址的，改了就对不上链）；
- ❌ 改 `history/` 里已收盘 bar 的值（first-write-wins；修正只能显式重建该区间）；
- ❌ 在已有数据根上直接改 `timeframes`（周期）——新建数据根；
- ❌ 反复改 `distill.yaml` / prompt 做"试参数"——每改一次 read 全量重调（贵）。试参数用 `patch`（只改策略/exit，零 LLM）；
- ✅ 日常只做：`history` → `read --dry-run` → `read` → `decision` → `audit`。

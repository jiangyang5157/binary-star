# Backtest SOP —— 回测 / 自进化数据集

> 目标：在独立的 `backtest/` 数据根里，按周补充历史数据 → 跑决策/审计 → 进化（patch），
> 形成一个**持续迭代、可回溯**的回测数据集。全部步骤可在 **Run 页 → Backtest 窗口** 分步完成。
> 数据格式与 `data/`、`mock/` **完全相同**（同 key / 同 manifest / 同一套页面）。

## 0. 一句话模型

```
backtest/<SYM>/history/         raw（只追加；重叠按 open_time 跳过，目标根优先）
backtest/<SYM>/{feature,read,decision,audit}/   内容寻址产物（按 key 追加，不覆盖不删除）
backtest/<SYM>/patch/           进化报告（历史）
backtest/logs/                  运行日志
```

- **没有额外版本控制**：key 由「输入 + 配置 hash + stage 行为版本」决定；输入/版本变 → 新 key → 新产物；旧产物留档。
  **当前视图** = 每个 ts 最新的 decision + 当前 exit 的 audit。
- **overlap**：raw 重复抓取自动跳过（已收盘 bar 不可变）；产物按 key 复用，不覆盖。
- **进化前统一刷新**：`decision` 全量（复用 read → **0 LLM**）→ `audit` 全量（**0 LLM**）→ `patch`。
  这样 `latest_decisions` 全部是当前版本，baseline 才干净（旧版本产物只留档、不进 baseline）。
- **采样率**：`manifest.default_grid_step`（每 N 根 15m bar 一个决策点）。`backtest/` 的两个 symbol 设为 `2`（**30m**）；
  已有决策的根改步长会混入不同采样率（预检会警告；换采样率建议新建根）。
- **raw 预热**：决策点要求 micro 窗口 240 根（2.5 天）+ macro 窗口 336 根（14 天）已收盘 + derived 在 ts 之前有数据。
  所以「最近 N 天决策」的 raw 要往前多拉 **~14 天**；只拉 N 天 raw → 窗口不满 → 合法决策点 = 0。

## 1. 启动

```bash
# 回测 dashboard（只看/只写 backtest/，不会碰 data/）
python3 -m src.dashboard.server --port 8091 --data-root backtest
#   → http://127.0.0.1:8091  （Run 页：/run）
# 实盘/日常 dashboard 继续：--port 8090（data/）

# 命令行等价：所有 stage CLI 用环境变量选数据根
BINARY_STAR_DATA_ROOT=backtest python3 -m src.stages.history XAUT --days 16
```

> `.env`（`DEEPSEEK_API_KEY` 等）现在 stage CLI 也会自动加载（`src/infrastructure/ai_factory.py`）；
> 缺 key 时预检会直接报错，不会白跑。

## 2. 首次建立（建议先 1 天验证流程，再 7 天）

**Run 页 → Backtest 窗口**：

1. 选 Symbol（XAUTUSDT / BTCUSDT）；**决策间隔** 默认取 manifest（backtest 根 = 30m）；**最近 N 天** 填 `1`（或填 From/To）。
2. 点 **预检**（0 写入 / 0 LLM）：
   - 合法决策点 N（请求数 vs 跳过数）、feature/read/decision 的「新建 / 复用」；
   - read 新建次数 = **LLM 次数**，按该根历史实测均值给预计耗时；
   - raw 覆盖情况（起点需 ≤ 哪一天）；缺 key / 窗口不满 / 混采样率会在这里提示；
   - 订单预估（经验区间）。
3. 点 **拉 raw**：按预检给的起点/终点补 history（`--from` = 窗口起点 − 14 天 − 1h，`--to` = 窗口末）；
   重叠自动跳过（`fetched=0` 也正常）。
4. 点 **计算（read + decision）**：唯一花钱的一步；进度 `[i/N]`、输出实时可见；中断/失败后**再点一次只补缺**。
5. 点 **审计**：窗口内已下单的 decision → 未来行情模拟；只写确定结果（tp/sl/no_fill）；open/pending 不落盘。
   Audit 区同步显示覆盖（decisions/orders/resolved/可定未审计/未定）。
6. 点 **▶ 运行进化（窗口）**：把窗口 ts 填进 Evolution 的 From/To，并用下方 Evolution 的当前配置（策略 / 参数网格 / 是否写回配置）直接运行；报告在下方（baseline vs chosen、候选排名、下一步）。想先改网格/策略：直接在 Evolution 区改，再点那里的 `▶ 运行 evolution`（用它自己的 From/To，可任意范围）或再点窗口的「运行进化（窗口）」。

**实测（2026-12-15，1 天 × 30m × 2 symbol，XAUT+BTC）**：

| | XAUTUSDT | BTCUSDT |
|---|---|---|
| raw 拉取（16 天，预热 + 窗口） | 2784 行（15m 1536 / 1h 384 / OI 384 / LS 384 / funding 96） ≈ 2s | 2736 行（funding 48）≈ 2s |
| 决策点（30m × 24h） | 48 | 48 |
| read（LLM） | 48 次 ≈ **8.5 分钟**（实测 ≈10.6s/次） | 48 次 ≈ **6.6 分钟**（≈8.2s/次） |
| order（全部 vp_trend） | 18 | 13 |
| audit | 17（tp 4 · sl 4 · no_fill 9）· open 1 | 9（sl 6 · no_fill 3）· open 4 |
| 净 R（已平仓） | −0.04R | −4.37R |
| patch（`--from/--to` 窗口、vp_trend、默认网格 6 候选） | **rejected**：train fills 5（胜率 80%，+2.57R）→ test fills 3（0%，−2.61R） | **rejected**：train fills 6（−4.37R）→ test fills 0 |
| 数据根体积 | 1.3 MB | 1.3 MB |

结论：**1 天样本只够验证流程**；patch 的 train/test 切分（70/30）在 48 个决策上只有 33/15，
`min_fills 5 / min_fills_test 2` 勉强够跑，但 out-of-sample 只有 0–3 笔成交 → 结论不可用。
**进化要等累积到 1–2 周样本**（见 §4）。另外真实 read 延迟比 mock 的 4.8–6.5s 慢且波动大（5–24s/次），
预计时间以预检里「该根实测均值」为准。

**命令行等价（首次 1 天）**：

```bash
export BINARY_STAR_DATA_ROOT=backtest
python3 -m src.stages.history XAUT --from 2026-11-30T02:00:00Z --to 2026-12-15T02:30:00Z
python3 -m src.stages.run XAUT --from 2026-12-14T03:00:00Z --to 2026-12-15T02:30:00Z --step 2 --progress
python3 -m src.stages.audit XAUT --from 2026-12-14T03:00:00Z --to 2026-12-15T02:30:00Z
python3 -m src.stages.patch XAUT --strategy vp_trend --from 2026-12-14T03:00:00Z --to 2026-12-15T02:30:00Z
```

（`run --from/--to --step` 走网格；`--step 2` = 30m。首次 `run` 会把 step 写进该 symbol 的 manifest（空根时）。）

## 3. 每周补充 5–7 天

同一页面/命令，只改范围（如「最近 7 天」或 From/To）：

1. **预检**：只对**还没有全链**的 ts 计新建（重叠的 ts 全部「复用」→ 0 LLM）。若 raw 只到上次末尾，
   预检会提示「raw 只到 …，窗口到 … → 先拉 raw」。
2. **拉 raw**：只补缺的 bar（重叠跳过）。
3. **计算**：只对新增 ts 调 read（LLM）；已读过的 0 成本。
4. **审计**：只对新增/未定的 order 落新 audit。
5. **统一刷新**（进化的前置，**0 LLM**）：把范围设为 **全量**（勾「全量」）→ 预检 → 计算（应显示 `read 新建 0`，
   只新建/复用 decision）→ 审计。这样 `latest_decisions` 全是当前版本（策略/exit 改了之后必须做）。
6. **运行进化**：窗口按钮会带入窗口范围；建议直接用**全量**（`From`/`To` 留空 = 到最新；
   或填累积区间）→ 候选按 chrono 70/30 切 train/test（test = 最近 30%）。

> 每次补完 / 采纳后都重复 5–6：这正是「持续自进化」的闭环：
> **补数据 → 统一刷新（0 LLM）→ 进化 → 若采纳 → 再统一刷新（0 LLM）→ 下一轮**。

## 4. 进化（patch）要点

- selection = 范围内每个 ts 最新的 decision（所以先做「统一刷新」）；baseline 用该 decision 的 chosen + 当前 exit 的 audit；
  候选在 read+feature 上重算目标策略 + 复用其它策略的 action → 重新仲裁 → 模拟。
- 采纳条件：chosen 的 train fitness 显著优于 baseline，且 **test（样本外）不差于 baseline**（`margin`）；
  不满足就 `rejected: … likely overfit`。`--apply` 才会写回 `config/strategies/<name>/config.yaml`。
- **样本量**：`min_fills 5 / min_fills_test 2`（CLI/常量）。1 天 48 决策 → train ~33 / test ~15 → 成交太少，
  基本只会 rejected。建议 **≥ 1 周**（30m 网格 ≈ 336 决策；1h ≈ 168）再认真看进化结论；2 周更稳。
- 采纳后：策略/exit hash 变 → 立刻做「全量 计算 + 审计」（0 LLM）→ 新版本成为 latest → 可继续下一轮。
- 回滚/对比：把策略配置改回旧值（或 `git checkout`）→ 重跑 decision/audit → 旧 key 自动命中旧产物；
  旧版本产物和 patch 报告一直都在。

## 5. 跨根导入（数据集扩充）—— 目前未做 UI（下一步）

**能搬什么**（格式相同，直接合并）：

| 内容 | 建议 | 说明 |
|---|---|---|
| `<SYM>/history/`（15m/1h/derived） | **必搬** | 合并后只补缺 ts；重叠按 first-write-wins |
| `<SYM>/read/` | 有条件下省 LLM | 仅当 feature_key + model/prompt/visual/read_version 相同（同 key）→ 拷贝即复用 |
| `feature/ decision/ audit/` | 可选 | 有 key 的产物；搬来后仍是旧版本视图，需「统一刷新」 |
| `<SYM>/patch/` | 可选 | 进化历史记录 |
| `live/` | **不要搬** | 实盘 loop 状态 / 实盘 trades，不属于回测 |
| `logs/` | 可选 | 运行日志 |

**手工步骤（当前）**：

```bash
# 1) 复制 raw（保留源；合并 = 追加到目标根）
cp -n data/XAUTUSDT/history/15m.jsonl           backtest/XAUTUSDT/history/15m.jsonl   # 需按行去重合并，见下
# 更好的做法：用 Python 逐行 merge（first-write-wins）：
#   读源+目标 → 按 open_time 合并 → 写回目标
# 2) 可选：拷贝同 key 的 read（文件名 <ts>_<key>.json 完全一致才有效）
cp -n data/XAUTUSDT/read/*.json backtest/XAUTUSDT/read/
# 3) 在 backtest dashboard 里：预检（全量）→ 计算 → 审计 → 进化
```

**后续把「导入/合并向导」做进 Run 页**：源 root + symbol + 内容类型（raw / +read / +全部产物 / +patch 记录）
→ 预览（新增 bar / 重叠跳过 / 可复用 read / 需新 LLM 的 read）→ 复制（保留源）→ 统一刷新 → 进化。

## 6. 常见问题

- **窗口内 0 个合法决策点**：raw 预热不够（macro 14 天 / micro 2.5 天）。看预检的「raw 起点需 ≤ …」→ 拉 raw。
- **`skipped > 0`**：窗口里有 ts 窗口未满（raw 起点太晚，或 raw 末尾还没到窗口末尾）→ 预检会指出是哪一种。
- **预检显示 `read 新建 0`**：全部复用（如全量刷新、或上次已跑过）；直接审计/进化即可。
- **缺 `DEEPSEEK_API_KEY`**：预检直接报错，不会启动；`.env` 或环境变量里补上。
- **批量跑失败**：凭据/认证类错误会 fast-fail（只记 1 条 error、剩余 ts 不再试）；网络/单点错误只跳过该 ts，
  再点一次「计算」只补缺。
- **改采样率**：`manifest.default_grid_step`（backtest 根 = 2 → 30m）。已有决策的根改步长会在预检里警告
  （会混入不同采样率）；建议换采样率就新建一个数据根（如 `backtest_15m/`）。
- **`data/` 与 `backtest/`**：两个 dashboard 各连各的根；`data/` 的 live loop 照常；回测不碰 live 状态。
- **磁盘/体积**：1 天 × 2 symbol 的完整产物 ≈ **2.7 MB**（raw 1.1MB + read/decision/audit 1.6MB）；
  1 周 ≈ 10–15 MB/2 symbol；read 是最贵的（LLM）。

## 7. 命令速查

```bash
export BINARY_STAR_DATA_ROOT=backtest

python3 -m src.stages.history XAUT --days 16                     # 拉 raw（尾部；只补缺）
python3 -m src.stages.run XAUT --from <t0> --to <t1> --step 2 --progress   # read+decision（唯一 LLM）
python3 -m src.stages.audit XAUT --from <t0> --to <t1>           # 审计（0 LLM；可补 forward）
python3 -m src.stages.audit XAUT --all                           # 全量审计（幂等）
python3 -m src.stages.patch XAUT --strategy vp_trend --from <t0> --to <t1>   # 进化（0 LLM）
python3 -m src.stages.patch XAUT --strategy vp_trend --all --apply           # 全量 + 采纳写回配置
# 单决定点：run / audit 支持 --ts；audit 支持 --decision-key k1,k2
```

Dashboard API（Run 页用；也可 curl）：

```
GET  /api/backtest/plan/{symbol}?days=1|from=&to=&step=&all=1&strategies=   # 预检（0 写入/0 LLM）
POST /api/jobs/run?kind=history&symbol=&ts_from=&ts_to=                    # 拉 raw
POST /api/jobs/run?kind=run&symbol=&ts_from=&ts_to=&step=&strategies=      # 计算
GET  /api/jobs/status                                                      # 进度/输出（[i/N]）
POST /api/audits/run?symbol=&ts_from=&ts_to=                               # 审计（窗口）
GET  /api/audits/status?symbol=                                            # 覆盖/进度
POST /api/jobs/run?kind=evolve&symbol=&strategy=&ts_from=&ts_to=&grid=&exit_grid=&apply=  # 进化
```

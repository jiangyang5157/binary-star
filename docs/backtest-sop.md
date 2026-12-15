# Backtest SOP —— 回测 / 自进化数据集

> 目标：在独立的 `backtest/` 数据根里，按周补充历史数据 → 跑决策/审计 → 进化（patch），
> 形成一个**持续迭代、可回溯**的回测数据集。全部步骤可在 **Run 页 → Backtest 窗口** 分步完成。
> 数据格式与 `data/`、`mock/` **完全相同**（同 key / 同 manifest / 同一套页面）。

## 0. 一句话模型

```
backtest/<SYM>/history/         raw（只追加；重叠按 open_time 跳过，目标根优先）
backtest/<SYM>/{feature,read,decision,audit}/   内容寻址产物（按 key 追加，不覆盖不删除）
backtest/<SYM>/patch/           进化报告（历史；含 accepted/applied/来源）
backtest/<SYM>/advice/          LLM 提议原始记录（prompt / 响应 / 校验；不进 patch 列表）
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
# 跑长任务（计算/审计/进化）时，若不想被「改 .py 触发的自动重载」打扰 → 加 --no-reload：
python3 -m src.dashboard.server --port 8091 --data-root backtest --no-reload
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
4. 点 **计算（read + decision）**：唯一花钱的一步；进度 `[i/N]`、输出实时可见（状态栏显示最新 `[i/N]` 进度行，
   `Stop` 可停；刷新/重开页面会自动续上进度）。中断/失败/Stop 后**再点一次只补缺**（已写入的 read/decision 全复用）。
   ⚠ 跑的时候别改 `.py`（含 `tests/` 以外的源码）——dashboard 默认 `reload=True`，`.py` 变更会自动重启服务并终止在跑任务；
   改 `.js/.html/.md` 不会。想彻底避免：用 `--no-reload` 启动（见 §1）。
5. 点 **审计**：窗口内已下单的 decision → 未来行情模拟；只写确定结果（tp/sl/no_fill）；open/pending 不落盘。
   Audit 区同步显示覆盖（decisions/orders/resolved/可定未审计/未定）；「最近审计」默认收起为一行摘要（最近 10 条已定结果的 TP/SL/no_fill 计数 + 最新一条 + 查看），点「展开最近审计」看明细（10 只是前端展示上限、与后端默认一致，不是业务规则；摘要计数只统计这批，全部统计看覆盖 tiles）。
6. 点 **运行进化（窗口）**：把窗口 ts 填进 Evolution 的 From/To，并按下方 Evolution 的**当前模式与配置**运行
   （网格搜索 = 0 LLM；LLM 复盘提议 = 1 次文本 LLM）；**只出报告、不改配置**。报告在下方：结论 + 来源 + 基线 vs 候选
   （train/test）+ 候选排名 + 下一步；若 `ACCEPTED` 且你要采纳 → 点报告里的 **「应用采纳（写回配置）」**（读完再决定）。
   想先改网格/策略：直接在 Evolution 区改，再点那里的 `运行 evolution`（用它自己的 From/To，可任意范围）。

**实测（2026-12-15，1 天 × 30m × 2 symbol，XAUT+BTC）**：

| | XAUTUSDT | BTCUSDT |
|---|---|---|
| raw 拉取（16 天，预热 + 窗口） | 2784 行（15m 1536 / 1h 384 / OI 384 / LS 384 / funding 96） ≈ 2s | 2736 行（funding 48）≈ 2s |
| 决策点（30m × 24h） | 48 | 48 |
| read（LLM） | 48 次 ≈ **8.5 分钟**（实测 ≈10.6s/次） | 48 次 ≈ **6.6 分钟**（≈8.2s/次） |
| order（全部 vp_trend） | 18 | 13 |
| audit | 17（tp 4 · sl 4 · no_fill 9）· open 1 | 9（sl 6 · no_fill 3）· open 4 |
| 净 R（已平仓） | −0.04R | −4.37R |
| patch（`--from/--to` 窗口、vp_trend、**当时默认网格 6 候选**） | **rejected**：train fills 5（胜率 80%，+2.57R）→ test fills 3（0%，−2.61R）；报告标「样本脆弱」 | **rejected**：train fills 6（−4.37R）→ test fills 0 |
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
python3 -m src.stages.patch XAUT --strategy vp_trend --from 2026-12-14T03:00:00Z --to 2026-12-15T02:30:00Z \
  --grid '{"structural_buffer_atr":[0.75,1.5,2.5],"target_source":["macro","micro"]}'
```

（`run --from/--to --step` 走网格；`--step 2` = 30m。首次 `run` 会把 step 写进该 symbol 的 manifest（空根时）。
⚠ **进化不再有默认网格**：`patch` 网格模式必须给 `--grid` 和/或 `--exit-grid`（至少一个参数），否则 `ERROR: 网格校验失败：网格为空…`（exit 2）；
LLM 模式（`--llm-propose`）不需要网格；`--eval-grid` 对照需要非空网格。）

## 3. 每周补充 5–7 天

同一页面/命令，只改范围（如「最近 7 天」或 From/To）：

1. **预检**：只对**还没有全链**的 ts 计新建（重叠的 ts 全部「复用」→ 0 LLM）。若 raw 只到上次末尾，
   预检会提示「raw 只到 …，窗口到 … → 先拉 raw」。
2. **拉 raw**：只补缺的 bar（重叠跳过）。
3. **计算**：只对新增 ts 调 read（LLM）；已读过的 0 成本。
4. **审计**：只对新增/未定的 order 落新 audit。
5. **统一刷新**（进化的前置；策略/exit 改了之后必须做）：已有 decision/audit 会变成旧版本 → 刷新成当前版本：
   - **推荐：刷新已有范围**（只重算已有 decisions；read 复用，**0 LLM**）：Backtest 窗口「该根已有」旁点 **`填入已有范围`**
     （或 Evolution 黄条 **`刷新已有（N 个，0 LLM）`**）→ 预检应显示 `read 新建 0` → 计算 → 审计。
   - 想补历史/新 ts 再勾 **全量**：全量 = raw 能支持的全部 ts，**可能包含从未读过的 ts** → 预检里的 `read 新建 N 次` 就是
     LLM 次数（如 XAUT 全量含 ~50 个未读 ts ≈ 7.4 分钟；BTC 全量只比已有多 2 个新 ts ≈ 0.3 分钟）。看预检再决定。
   - Evolution 选择集只收**当前版本** decision；旧版本会显示 `旧版本跳过 N` 并给「刷新已有」按钮。
6. **运行进化**：窗口按钮会带入窗口范围；建议直接用**全量**（`From`/`To` 留空 = 到最新；
   或填累积区间）→ 可用**网格搜索**（0 LLM）或 **LLM 复盘提议**（1 次文本 LLM，读 train-only 证据 → 给诊断 +
   网格 → 本地核对；默认不对手填网格对照，可勾选）；候选按 chrono 70/30 切 train/test（test = 最近 30%）。
   报告是**建议**；`ACCEPTED` 且确定采纳 → 在报告里点「应用采纳（写回配置）」。

> 每次补完 / 采纳后都重复 5–6：这正是「持续自进化」的闭环：
> **补数据 → 刷新（已有范围 0 LLM；补新 ts 才看全量/LLM）→ 进化 → 若采纳 → 按报告下一步刷新 → 下一轮**。
> 写回后报告会按影响面给「下一步」：**只影响当前 symbol**（策略与 exit 都是 per-symbol 覆盖）→ 策略变 = 当前 symbol 全量 计算（read 复用，0 LLM）+ 审计；只 exit 变 → 只审计。global 默认不改、其它 symbol 不变。
>
> **配置作用域（per-symbol 覆盖）**：策略参数默认在 `config/strategies/<name>/config.yaml`（**global 默认**，新 symbol 用）＋ `config/strategies/<name>/symbols/<SYMBOL>.yaml`（**该 symbol 覆盖**，只写差异键）；生效值 = global ⊕ 覆盖（chips 里每项标 `global` / `覆盖`）。也可在该覆盖文件写 `enabled: false` **单独关掉某 symbol 的某策略**（默认策略列表/当前版本/进化都按 symbol 过滤；apply 不写 `enabled`/`allowed_macro`，需手动改）。**「应用采纳」永远只写该 symbol 的覆盖文件**（不改 global、不影响其它 symbol）；`Strategy` 版本 hash 也按 symbol 生效值算：**没有覆盖的 symbol 版本与旧版完全一致**（现有 read/decision/audit 不失效），只有加了/改了覆盖的 symbol 变旧 → 它的 decision/audit 0 LLM 重算。

### 大窗口回填（28~29 天，约 $5 LLM）

> 目的：把样本从 3 天扩到 ~29 天，再按 symbol 进化。**read 是唯一花钱步骤**（约 $0.002/次），之后策略/exit 实验全部 0 LLM。

- **数据上限**：OI / 多空比交易所只保留 ~30 天（30 天整会被 API 拒，实测 29.5 天可用 → 代码取 29.4 天）；决策点还要 14 天 macro 预热 → raw 需 **43 天**。`history` 现在会自动补齐派生：缺前段（向前回填 raw 时）或缺最新段（新 ts）都会补拉，并按合并后的派生算版本（现有 read 里只有最新几条会因派生补齐而变化 → 重读）。
- **顺序很重要：From/To → 「预检」 → 「拉 raw」 →（自动预检）→ 「计算」 → 「审计」**。「预检」支持 From/To 与「全量」；**填写 From 后「最近 N 天」自动失效（留空/保持任意值都行，不用管它）**；「最近 N 天」只在 From 留空时生效；To 填了 → 终点 = To，留空 → 最后一根已收盘网格 bar。改完 From/To 后直接点「拉 raw」/「计算」/「审计」现在会**先按当前 From/To 自动预检**再继续（之前会误用上一次预检的范围 → 只补默认窗口尾部/跑错窗口）；预检框新增 **「拉 raw 范围」** 一行（= 按当前窗口算出的补数起点/终点，如 `11/02 12:00 → 12/15 20:00 NZ`）。
- **做法（dashboard，一个 symbol 一个 symbol 做）**：
  1. 重启 dashboard 加载新代码：`python3 -m src.dashboard.server --port 8091 --data-root backtest --no-reload`（`--no-reload` 避免热重载打断长任务）。
  2. Run 页 Backtest 窗口：Symbol=`XAUTUSDT`，**From=`2026-11-16T00:00:00Z`**、**To=`2026-12-15T08:00:00Z`**（约 29 天）；先点 **「拉 raw」**（会自动向前补 klines 到 ~11-02 + 补派生到 ~11-15；~10 秒）。
  3. 拉 raw 完成后自动/手动 **「预检」**，确认：`合法决策点 ≈ 1409`、`read 新建 ≈ 1361 · 复用 48`（BTC 为 `新建 ≈ 1269 · 复用 140`）、无「混入采样率」警告。
  4. 点 **「计算（read + decision）」**（XAUT ≈ 3.3h，BTC ≈ 3.1h；可在页面看进度；期间不要重启/改 `.py`）→ 完成后点 **「审计」**（0 LLM）。
  5. 换 `BTCUSDT` 重复 2–4。
- **常见坑**：只点「拉 raw」而没先预检（或用默认「最近 1 天」窗口）→ raw 只补尾部、预检仍是 `48 个 ts`（= 最近 1 天），不是 ~1409；此时 raw 起点仍 ~11/29。请先填 From/To → 点「预检」确认 `合法 ≈ 1409` 且 `拉 raw 范围` 从 ~11/02 起 → 再点「拉 raw」。拉 raw 时若顺带把派生（OI/LS/funding）补到最新，会让最新几条已读 ts 的 read key 变化（XAUT 9 条 / BTC 7 条）→ 全量计算时会重读（~$0.03，更准），其余复用。
- **成本/时间**：两 symbol 合计新 read ≈ **2630 次** ≈ **$5.3**；串行 ~6.5h（或第二个 symbol 等第一个完再跑）；磁盘 ~60–80MB。现有 read 中 XAUT 48 / BTC 140 复用；XAUT 最新 9 条、BTC 最新 7 条因派生补齐到最新会重读（~$0.03，更准）。现有 XAUT 旧 9 条在全量 decision/audit 后自动变当前版本（0 LLM）。
- 之后：每 symbol 各自进化（train 70% / test 30% ≈ 986 / 423 decisions；预计 BTC test 成交 ~20–25、XAUT ~25–30），ACCEPTED 写回 = 各自 symbol override。

## 4. 进化（Evolution）要点

> 完整设计见 [`evolution-design.md`](evolution-design.md)。这里只列操作要点与判断口径。

**两种模式**（同一个确定性评估器；0 重读 read）：
- **网格搜索**（`mode=grid`，0 LLM）：**你自己填**策略/exit 网格（**无默认网格**：网格编辑器初始为空，至少填一个参数；空网格运行会被校验拦下）→ 枚举候选 → train 选优 → test 验收。
- **LLM 复盘提议**（`mode=llm`，`patch --llm-propose`，**1 次文本 LLM**）：把
  `目标策略/仲裁/模拟/exit 源码 + 参数域 + 当前生效配置（策略 = global ⊕ 本 symbol 覆盖；exit = 本 symbol 合并值；含来源）+ train 区间逐笔/聚合 + 最近 patch 摘要`
  交给 LLM（**不给 test 结果**）→ 它输出 `diagnosis + grid/exit_grid + grid_notes（+ 可选 candidates）` → 白名单/域/规模校验 →
  交同一个评估器。LLM 只出假设，**不参与判定、不直接写 config**。`grid` 为空（"样本不足/不建议调参"）不算失败：报告保留诊断、
  候选为空、不改配置。冒烟：1 天 XAUT 的 prompt ≈ 35K 字符（≈10K tokens），1 次调用；评估 6–10 个候选 ≈ 秒级。
- 对照：LLM 模式下勾「同时评估当前网格（对照）」（默认不勾）→ 手填网格候选与 LLM 候选同报告按「来源」列对比；
  不勾时手填网格不参与评估。**勾对照需要网格非空**（空网格 → 提示/校验报错）；LLM 模式本身不需要手填网格。
- 可多轮：每次 LLM 提议的证据里带最近 4 次 patch 摘要（含上次诊断/网格），可再点一次让它避开失败方向（手动，不自动循环）。

**selection 与版本**（同 `GET /api/patches` 预览）：
- 范围内每 ts 最新 decision；**只收当前版本**（策略版本、read 的 model/prompt/visual/read_version、distill、decision_version）+
  窗口/产物可用；否则 `旧版本跳过 N` / `窗口不足跳过 N`（报告与预览都计数）；全被跳过 → 报错提示先「刷新已有范围/全量」。
- 先过滤后按时间序 **70/30** 切 train/test；test 只验收、不给 LLM。
- **进化哪个策略？** 看 Evolution「**各策略 baseline**」表（当前配置 · 当前版本 · 本区间，按仲裁后结果）：`产生 orders` / `被选中 orders` / `fills` / `胜-负` / `total R` / `train·test fills`；
  - 标 `可进化`（train fills ≥ min_fills 且 test fills ≥ min_fills_test）→ 值得跑；
  - 标 `数据不足` → 样本不够，建议忽略；
  - 标 `验收退化`（基线 test fills < min_fills_test）→ 验收公式退化（基线 test fitness = −∞ → 任何 test fills 达标的候选都会"赢"基线，哪怕亏钱）→ 该策略的 ACCEPTED 不可信，**别采纳**，等样本够再调。
  - 例（BTC 28d）：`vp_trend` 219 orders / 123 fills（train 84 / test 39）→ 可进化；`vp_range` 3 orders（train 2 / test 1）→ 数据不足 + 验收退化 → 只调 vp_trend。
  - 一轮进化只调**一个**目标策略（+ 可选 exit）；另一个策略用已存 action 固定参与仲裁 → 两个都值得调才各跑一轮（中间 apply 后要刷新；**exit 是 symbol 级共享，只在一轮里调**；先 apply 一个后，另一个旧报告作废、要重跑）。
- 同一 symbol、同一目标策略；exit 必须是**当前 exit policy** 的 audit（key 强制；缺的按当前 exit 现算）；
  exit 是 per-symbol 生效（`execution.yaml` 全局默认 ⊕ `config/symbols/<SYM>.yaml` 覆盖，deep merge）。
- **LLM 提议参数**在 `config/system.yaml → llm.advice`（默认 `temperature 0.2 / max_output_tokens 2048 / thinking false`；提议不按 key 复用、不进 hash、不触发重读）；**read 采样是代码常量**（`pipeline/read.py: READ_TEMPERATURE=0.3`、强制 JSON、thinking 关；改它必须 bump `READ_VERSION`）。
- **schema 的 `why`**：每个参数域（min/max）的机制/经验依据（如手续费/RR、ATR 带宽、trailing 抖动）；它是**防呆护栏 + 搜索域**，不是统计最优证明；改域时同步更新 `why` 并做边界/敏感性检查。
- 门槛：`min_fills` / `min_fills_test`（默认 5 / 2，Evolution「高级」可调；`margin=1.0` 固定）；train `fitness=total_r`；
  test 必须 > 基线 test + margin 才 ACCEPTED；`test fills < 5` 或 `train fills < 10` → 报告标「样本脆弱」。
- 样本量：1 天 48 决策 → train 33 / test 15（已结算 5/3）→ 基本只会 rejected 且「样本脆弱」。建议 **≥ 1 周**再认真看结论。

**两个文件别混**：`patch/<run_id>.json` = 正式报告（LLM 模式含 LLM 提议摘要；评估/选优/test 验收/结论全是**本地代码**，LLM 不决定 ACCEPTED）；`advice/<run_id>.json` = 仅 LLM 模式的原始提议档案（LLM 看到的完整 prompt、原始响应、校验/被拒项；网格模式 0 LLM 没有 advice）。平时看 patch；复盘 LLM 为什么这么提议看 advice（`patch.proposal.advice_ref` 指向同 run_id）。

**页面顺序**：Backtest 窗口 → Audit → Evolution → 单点试算（Run once，默认收起的调试折叠；只在查某个 ts 会怎么决策时用，日常回填/进化用不到；展开后「最近决策」只显示最近 3 条，其余去「全部决策 →」）。Backtest 窗口字段下有一行 From/To 留空规则。页面**不再放「怎么读报告 · 口径速查」折叠**；跨区块口径（选择集/旧版本跳过、验收退化、基线/ACCEPTED、0 LLM、写回范围、patch vs advice 等）以本文档为准，单项操作看各区块 hint/tooltip。

**怎么读报告（UI）**：LLM 诊断/网格说明是自然语言卡片；提议网格用 `参数 ∈ {…}` chips（搜索空间；「带入网格编辑器」只把网格复制到上方编辑器并切到网格 tab，不自动运行/不改配置）；候选参数覆盖与「当前生效配置」都用紧凑表（参数 / 值 / 类别或来源，悬停参数名看说明）；**候选排名默认收起**（点「展开候选排名」看候选池明细；切报告自动收起）；patch 历史 Reason 显示中文短结论（原始英文 reason 在 tooltip；列已合并 来源/策略 腾出宽度，不再硬截断）。

**报告 → 采纳 → 写回**（report-first）：
- 运行只出报告：`ACCEPTED / REJECTED / NO PROPOSAL` + 中文结论（持平 / 过拟合 / 样本外也赢）+ 来源 + 参数覆盖 +
  基线 vs 候选（train/test）+ 候选排名（来源：网格/LLM 网格/LLM 候选；chosen 高亮；样本不足）+ 下一步；LLM 模式另有
  诊断 / 提议网格（`带入网格`）/ 被拒提议。
- **写回前二次校验**：apply 写盘前再按 schema 校验 chosen/patch 的覆盖（未知键/类型/域/枚举 → 拒绝且不写任何文件；防手改/异常报告写坏配置；`enabled`/`allowed_macro`/`partial_tp` 等不在白名单会被拒）；正常报告已校验过，结果不变。
- **写回要你确认**：`ACCEPTED` 的报告上点「应用采纳（写回配置）」（=`POST /api/patches/{symbol}/{run_id}/apply`）。
  写回内容：策略覆盖 → `config/strategies/<name>/symbols/<SYM>.yaml`（**仅该 symbol**；行级 patch 保注释；**不改** `config/strategies/<name>/config.yaml` 全局默认）；exit 覆盖 → `config/symbols/<SYM>.yaml` 的
  `exit_policy`（**仅该 symbol**；不动 `execution.yaml` 全局默认）。写后回读校验（策略按合并后的生效值校验，失败回滚）；报告记录
  `applied`（old→new、文件、新策略版本、新 exit hash）。apply 前校验报告 accepted/未写回 + 当前策略版本与 exit hash 与评估时一致
  （不一致 → 409，重跑评估）；mock 数据根拒绝写回（样例）。
- `REJECTED` = 放弃：不点即可、不改任何配置（历史保留）。回滚：`git checkout config/` 或按 `applied` 的 old 值改回。
- 采纳后：**只有当前 symbol 的版本变** → 策略变：该 symbol **全量 计算（0 LLM）→ 审计 → 再进化**；只 exit 变：只审计。其它 symbol 不受影响（global 默认未改）；若想让所有 symbol 都用新值，手动改 `config/strategies/<name>/config.yaml` 或分别 apply。
- 命令行等价：`patch SYMBOL --strategy vp_trend --all --llm-propose`（提议+评估，只出报告）；
  `--eval-grid`（对照手填网格）；`--min-fills/--min-fills-test`；`--apply`（脚本用；跑完立即写回，含 exit）；
  失败信息看 `ERROR:`（exit 2）。

## 5. 跨根导入（数据集扩充）—— 目前未做 UI（下一步）

**能搬什么**（格式相同，直接合并）：

| 内容 | 建议 | 说明 |
|---|---|---|
| `<SYM>/history/`（15m/1h/derived） | **必搬** | 合并后只补缺 ts；重叠按 first-write-wins |
| `<SYM>/read/` | 有条件下省 LLM | 仅当 feature_key + model/prompt/visual/read_version 相同（同 key）→ 拷贝即复用 |
| `feature/ decision/ audit/` | 可选 | 有 key 的产物；搬来后仍是旧版本视图，需「刷新已有范围」（或全量） |
| `<SYM>/patch/` | 可选 | 进化历史记录（含 LLM 模式报告） |
| `<SYM>/advice/` | 可选 | LLM 提议的原始 prompt/响应（复盘用；不参与评估） |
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
- **计算跑到一半想停 / 页面刷新 / 服务重启了**：点 `Stop`（Backtest 窗口动作条）→ 状态变「已停止（已完成的保留；再点继续只补缺）」；
  刷新页面会自动续上正在跑的「拉 raw/计算」进度。**若服务被自动重载或重启**：在跑的 job 会被终止，但已写盘的
  read/decision 保留 → 重新预检应显示「复用 N · 新建剩余」→ 再点「计算」只补缺（不会重复调已完成的 LLM）。
- **改采样率**：`manifest.default_grid_step`（backtest 根 = 2 → 30m）。已有决策的根改步长会在预检里警告
  （会混入不同采样率）；建议换采样率就新建一个数据根（如 `backtest_15m/`）。
- **`data/` 与 `backtest/`**：两个 dashboard 各连各的根；`data/` 的 live loop 照常；回测不碰 live 状态。
- **网格模式提示「网格为空」/ 运行按钮灰**：现在**没有默认网格**——在「策略参数网格 / Exit 网格」里至少加一行（如 `structural_buffer_atr → 0.75, 1.5, 2.5`），或改用 `LLM 复盘提议`（不需要填网格）；勾了「同时评估当前网格（对照）」也必须先填网格。
- **Decisions / Performance 顶部「数据集有旧版本 · 9 条旧策略版本」**：这些 decision 是用旧配置算的（策略版本 / read / distill 比当前旧）——例如 XAUT 最早的 9 个 ts（`12/14 16:00 → 20:00` NZ，UTC `03:00 → 07:00`），是 apply 新配置后只刷新了「最近 1 天」留下的 9 个；进化/最新口径只认当前版本。
  横幅现在按 symbol 列出条数 + 范围，点 **`刷新这 9 个（0 LLM）`** → 自动带 `symbol + from/to` 跳到 Run 页（不勾全量、自动预检、状态行提示 `read 新建 0 · decision 新建 9`）→ 点「计算」→「审计」即可（read 复用，只重算这 9 个）。
  手动做法：Backtest 窗口选 XAUTUSDT、**不勾全量**、From=`2026-12-14T03:00:00Z`、To=`2026-12-14T07:00:00Z`（旧版本范围）→ 预检 → 计算 → 审计；或直接点 Evolution 的「刷新已有（48 个，0 LLM）」（重算 9 个旧的，其余 39 个复用）。旧版本不是坏数据：旧产物保留，回滚配置后旧 key 又能命中。
  ⚠ **算了之后还是显示旧版本？** 先看预检的 `合法 N 个`：本次应是 **9**；如果显示 **47**（或 46/48 等），说明跑的是默认「最近 1 天」窗口（`12-14 21:00 → 12-15 20:00 NZ`），它**早于**旧版本的 `12-14 16:00 → 20:00 NZ`，所以旧的那 9 个没被重算（常见原因：点侧栏 Run / 刷新成 `/run` 无参数 → 回到最近 1 天；或手动改了 From/To）。
  现在预检框会直接警告：**`该根还有 9 条旧版本（…）不在本次窗口内 → 本次计算不会刷新它们`** + 按钮 **`填入旧版本范围（9 个，0 LLM）`**；点它即自动取消全量、填 From/To=旧版本范围、重新预检 → 确认 `合法 9 · read 新建 0 · decision 新建 9` → 计算 → 审计。或刷新页面后从横幅按钮重进（带 `from/to` 参数）。
  ⚠ **「决策间隔」要跟该 symbol 的 manifest 一致**（backtest 根 = 30m）：预检框会显示 `合法 9 个决策点 · 30m 网格`；若显示 15m（`合法 17` / `read 新建 >0` / 「改用 15m 会混入不同采样率」警告）→ 把「决策间隔」改成 **30m** 再预检（或重新从横幅点一次/刷新页面）。默认不手动改步长时按 manifest 走（15m 会把 03:00→07:00 切成 17 个 ts，其中 8 个是从未读过的 15m 点 → 会调 LLM，且混采样率）。
- **进化显示「旧版本跳过 N」**：策略/read/distill/decision 版本更新后还没刷新 → 点黄条 **`刷新已有（N 个，0 LLM）`**（自动填 From/To=已有范围、不勾全量、预检；read 复用，通常 `read 新建 0`）→ 计算 → 审计。
  想补历史再勾全量（全量可能含未读 ts → 看预检的 `read 新建` 次数）。**不要再把「全量」当成「一定 0 LLM」**：只有 read 已有的范围才是 0 LLM。
- **报告提示「配置已变：当前配置 ≠ 评估时」/「应用采纳」不见了**：评估之后策略参数或 exit 被改过（手动改 / 另一份报告写回）→ 该报告不能再写回；
  重新跑一次进化。旧报告仍可查看（历史里「查看」）。若显示「已写回后被手动修改」= 写回之后又手改了配置，报告仅作参考。
- **报告提示「已写回后被手动修改」**：`applied.new_strategy_version` / `new_exit_policy_hash` 与当前配置不一致（如写回后又手改了 `min_rr`）→ 当前跑的是
  手改后的配置；刷新数据后以当前配置为基线重新进化即可。
- **报告出现「旧版报告：无选择集/版本元数据」**：那是旧格式报告（如 1 天样本时期），样本提示按当时样本计算（如 `chosen train 7 / test 0`）；不要拿它和当前选择集对比。
- **「应用采纳」确认框里的「将跳过」「作用域」「影响 symbol」**：策略参数=仅当前 symbol 的 symbol 覆盖（global 默认不改，其它 symbol 不受影响）；exit=仅当前 symbol；等于当前生效值的键不会写入（跳过）。生效值 = global 默认 ⊕ 本 symbol 覆盖（chips 标 `global` / `覆盖`）。
- **进化结果一直是 `REJECTED`**：先看 `选择`（样本量/旧版本跳过）与「样本脆弱」提示；再看是否 train 最优=基线（网格里没有更好）
  或 train 好 test 差（过拟合）。1 天样本属正常；攒样本、扩 From/To、放宽网格或换策略再试。
- **LLM 提议一直失败/被拒**：看报告 `被拒提议` 与 `advice/<run_id>.json`（原始响应/校验）；常见：未知参数名、值超域、
  网格 >60 组合、JSON 坏（会自动重试 1 次）；可改用网格搜索。
- **「应用采纳」按钮点不了/409**：确认报告是 `ACCEPTED` 且未写回；若提示「配置自评估后已变化」→ 配置（策略/exit）在评估后改过，
  重新跑一次进化再应用；mock 根不支持写回（样例）。
- **exit 写回后要做什么**：`config/symbols/<SYM>.yaml` 的 `exit_policy` 变了 → 该 symbol 的 audit 失效；
  下一步「全量 计算（0 LLM）→ 审计 → 再进化」；live loop 也会按新 exit 执行（配置是共享的，留意影响）。
- **磁盘/体积**：1 天 × 2 symbol 的完整产物 ≈ **2.7 MB**（raw 1.1MB + read/decision/audit 1.6MB）；
  1 周 ≈ 10–15 MB/2 symbol；read 是最贵的（LLM）。

## 7. 命令速查

```bash
export BINARY_STAR_DATA_ROOT=backtest

python3 -m src.stages.history XAUT --days 16                     # 拉 raw（尾部；只补缺）
python3 -m src.stages.run XAUT --from <t0> --to <t1> --step 2 --progress   # read+decision（唯一 LLM）
python3 -m src.stages.audit XAUT --from <t0> --to <t1>           # 审计（0 LLM；可补 forward）
python3 -m src.stages.audit XAUT --all                           # 全量审计（幂等）
python3 -m src.stages.patch XAUT --strategy vp_trend --from <t0> --to <t1>   # 网格进化（0 LLM；只出报告）
python3 -m src.stages.patch XAUT --strategy vp_trend --all --llm-propose      # LLM 复盘提议 + 本地核对（1 次文本 LLM）
python3 -m src.stages.patch XAUT --strategy vp_trend --all --llm-propose --grid '<json>' --eval-grid  # LLM + 手填网格对照
python3 -m src.stages.patch XAUT --strategy vp_trend --all --min-fills 5 --min-fills-test 2
python3 -m src.stages.patch XAUT --strategy vp_trend --all --apply           # 脚本用：被采纳时立即写回（per-symbol 策略覆盖 + per-symbol exit）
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
POST /api/jobs/run?kind=evolve&symbol=&strategy=&ts_from=&ts_to=&mode=grid|llm
     &min_fills=&min_fills_test=&include_grid=1&grid=&exit_grid=   # 进化（只出报告；不传 apply）
GET  /api/patches/{symbol}?ts_from=&ts_to=                      # 进化历史 + selection 预览（当前版本过滤/跳过/门槛）
POST /api/patches/{symbol}/{run_id}/apply                       # 应用采纳（写回该 symbol 策略覆盖 + per-symbol exit；不改 global）
```

> `apply` 只由「应用采纳」触发（读完报告后）；`mock` 数据根拒绝写回。`/api/patches` 返回的 `patches` 含新/旧报告，
> 新字段见 `evolution-design.md` §6。

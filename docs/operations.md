# 操作手册

> 日常操作速查。数据维护细节见 [`data-sop.md`](data-sop.md)；样例数据根见 [`../mock/README.md`](../mock/README.md)；
> **回测 / 自进化数据集（`backtest/`）见 [`backtest-sop.md`](backtest-sop.md)**。

数据根默认 `data/`（`config/system.yaml → data.root`；`BINARY_STAR_DATA_ROOT` 环境变量可覆盖，server 的 `--data-root` 也是这个入口）。

## 1. 新标的初始化（一次性）

```bash
python3 -m src.stages.history BTC --days 30       # 1) raw history（klines + derived；只拉缺的）
python3 -m src.stages.read BTC --all --dry-run    # 2) 先看 read 会调多少次 LLM
python3 -m src.stages.run BTC --all               # 3) 1→4（feature → read → decision）
python3 -m src.stages.audit BTC --all             # 4) audit（只写 resolved；幂等）
```

## 2. 日常决策（单次，不下单）

```bash
python3 -m src.stages.run XAUT --strategies vp_trend,vp_range --ts now
# 或顺带审计：... --ts now --audit
```

输出：`feature / read / decision` 三个 artifact；`--ts` 缺省 = 最后一根已收盘 micro bar（`now`）。

## 3. 数据增量（每天/每周）

```bash
python3 -m src.stages.history XAUT                 # 补 raw（尾部 + derived）
python3 -m src.stages.read XAUT --all --dry-run    # 看成本（只数"没 read 的"）
python3 -m src.stages.run XAUT --all               # 补 read + decision（已有 read 自动复用）
python3 -m src.stages.audit XAUT --all             # 刷新 audit（幂等）
```

- 单层也能单独跑：`src.stages.feature` / `src.stages.read` / `src.stages.decision` / `src.stages.audit`（都支持 `--ts` / `--from --to` / `--all` / `--step`）。
- `read` 是唯一花钱的层；改策略/exit 只需重跑 `decision` / `audit`（零 LLM）。

## 4. 审计 / 进化

```bash
# 审计：有 order 的最新 decision → 模拟；只写 resolved（tp/sl/no_fill）；open/pending 不落盘
python3 -m src.stages.audit XAUT --all
python3 -m src.stages.audit XAUT --ts 2026-12-14T02:00          # 单点
python3 -m src.stages.audit XAUT --all --no-fetch               # 不向市场补 forward raw

# 进化（patch）：两种模式 → 同一个确定性评估器（train 选优 → test 验收；不重调 read）
# A) 网格搜索（0 LLM；只出报告）
python3 -m src.stages.patch XAUT --strategy vp_trend --all \
  --grid '{"structural_buffer_atr":[0.75,1.5,2.5],"target_source":["macro","micro"]}' \
  --exit-grid '{"trail_distance_r":[1.0,2.0,3.0]}'
# B) LLM 复盘提议（1 次文本 LLM 读 train-only 证据 → 诊断+网格 → 白名单校验 → 本地核对；只出报告）
python3 -m src.stages.patch XAUT --strategy vp_trend --all --llm-propose
python3 -m src.stages.patch XAUT --strategy vp_trend --all --llm-propose \
  --grid '<json>' --eval-grid            # 同时评估手填网格作对照
# 默认只出报告；--apply 才写回（per-symbol 策略覆盖 + per-symbol exit 覆盖；不改 global 默认）；UI 用报告上的「应用采纳」按钮
# ⚠ 网格模式无默认网格：必须至少给 --grid 或 --exit-grid 之一（空 → ERROR 网格为空，exit 2）；--llm-propose 不需要网格
```

- 两种模式共用 `src/stages/patch.py` 的评估器；LLM 只出**假设**（`diagnosis` + `grid`/`exit_grid` + 可选 candidates），
  白名单/域/规模校验（`config/strategies/<name>/schema.yaml`、`config/exit_policy_schema.yaml`）后交本地评估；
  证据只含 **train**（test 结果不给 LLM）。LLM 提议细节与输出契约见 [`evolution-design.md`](evolution-design.md)。
- selection = 范围内每 ts 最新 + **当前版本**（策略/read/distill/decision_version）+ 窗口/产物可用；旧版本/窗口不足会**跳过并计数**
  （报告与 `/api/patches` 预览同口径）；全被跳过 → 先「全量 计算 + 审计」。先过滤后切 train/test（70/30）。
- 候选只在内存评估（不落盘）→ 报告写 `patch/<run_id>.json`；LLM 原始记录写 `advice/<run_id>.json`。
- **写回（report-first）**：`ACCEPTED` 的报告才会出现「应用采纳（写回配置）」；
  策略覆盖 → `config/strategies/<name>/symbols/<SYMBOL>.yaml`（**仅该 symbol**；不改 `config.yaml` 全局默认）；exit 覆盖 → `config/symbols/<SYMBOL>.yaml` 的 `exit_policy`
  （仅该 symbol，行级保注释，不动 execution.yaml 全局）；apply 前校验报告未写回 + 当前配置未变；记录 `applied`（old→new + 新 hash）。
  生效值 = global 默认 ⊕ 该 symbol 覆盖；**无覆盖的 symbol 版本与旧版一致**（不失效）；下一步只影响当前 symbol。
  报告里显示 `ACCEPTED·未写回` / `ACCEPTED·已写回` / `REJECTED` / `NO PROPOSAL`。
- 事后对比/回滚：改回策略配置或 exit 参数再跑 `decision`/`audit` → 旧版本 key 自动命中（旧产物仍在）；或 `git checkout config/`。

## 5. Dashboard

```bash
python3 -m src.dashboard.server --port 8090            # http://127.0.0.1:8090  （/ → /live）
python3 scripts/build_mock.py                          # 重新生成 mock/ 样例数据根（本地，gitignore）
python3 -m src.dashboard.server --port 8090 --data-root mock   # 用 mock/ 样例看界面（不碰 data/）
python3 -m src.dashboard.server --port 8091 --data-root backtest   # 回测 dashboard（只看/只写 backtest/）
python3 -m src.dashboard.server --port 8091 --data-root backtest --no-reload   # 跑长任务时推荐：改 .py 也不重启/不杀任务
```

> **Ctrl-C / 退出行为**：`--no-reload` 时用 `_GracefulServer`：收到 SIGINT/SIGTERM 先 `request_shutdown()`（SSE `/api/stream` 立即收尾、在跑的 job/audit 子进程被 terminate 并记 `job done stopped`）→ 再走 uvicorn 退出；所以**不再打印 `Cancel N running task(s), timeout graceful shutdown exceeded` / `CancelledError` traceback**（即使有页面开着 SSE）。另外 uvicorn 0.49 的 `capture_signals` 在优雅关闭后会把捕获的 SIGINT 重新 raise → Python 3.14 的 `asyncio.run` 转成 `KeyboardInterrupt`（服务其实已退出完，纯假 traceback）；`main()` 已 `except KeyboardInterrupt: pass`，实测 Ctrl-C 日志只到 `Finished server process [pid]` 为止、无 traceback。已落盘的 read/decision/audit 保留；重启后重新「计算/审计」只补缺。仍建议：**长任务在跑时先点 Stop 或等它结束再 Ctrl-C**（Ctrl-C 会终止它，不会丢已落盘进度）。`--reload` 模式由 uvicorn 自己管理 reloader，Ctrl-C 的 traceback 仍可能出现（纯日志噪音，数据无影响）。
>
> **reload 与长任务**：默认 `reload=True`（uvicorn 监听项目内 `*.py`；已排除 `data/mock/backtest/tests/docs/scripts`）。
> 排队跑「计算 / 审计 / 进化」时，**改 `.py`（含 `tests/` 除外已排除）会触发自动重启并终止在跑的子任务**；
> 改 `.js/.html/.css/.md` 不会。跑长任务期间要么别动 `.py`，要么用 `--no-reload` 启动。
> Backtest 窗口的 `Stop` 可停止「拉 raw / 计算 / 从窗口启动的进化」；中断后已完成的 ts 保留，再点只补缺；
> 刷新/重开页面会自动续上正在跑的「拉 raw / 计算」进度。
> 运行中的任务在页面顶部有 **sticky 运行条**（进度 + Stop）；失败/停止会保留到手动关闭；服务重启/断连时顶部显示
> 「无法连接服务（可能正在重启）· 自动重试中…」并在恢复后自动重载当前页数据（`onConn`）。时间统一显示为本地
> **NZ（Asia/Auckland）**，From/To 输入为 **UTC ISO**。

页面：
- **Live** — gate 板：最新 decision（read + 结果 TP/SL/NO_FILL/OPEN/HOLD + 各策略 reason）· 持仓（PENDING 已等/超时 · 开仓决策链接 · 当前 R/距 SL/TP）· 最近 live 平仓 · loop 事件 · Loop 控制；
- **Decisions** — 列表：Time/Symbol/Macro·Micro/Conf/Strategy/Direction/RR/**Result**（TP/SL/NO_FILL/OPEN/HOLD + R）；**服务端筛选**（Symbol/Result/Strategy/Direction/搜索）+ **紧凑统计条**（文本式 `共 · orders · resolved · TP · SL · NO_FILL · OPEN · HOLD · 胜率 · 净`，`·` 分隔、无 pill 内边距，左对齐筛选栏，保留语义色与 OPEN tooltip）+ **URL 状态**（可刷新/分享）+ 顶部**数据集新鲜度**提示（**旧版本按 symbol 列出条数 + 范围 + 「刷新这 N 个（0 LLM）」**→ 带 `symbol/from/to/refresh=1` 跳 Run 页自动填范围+预检；旧版本=用旧配置算的 decision，进化只用当前版本）；整行可点进详情；
- **Decision 详情** — 状态徽章 · Order / Outcome（audit）· Actions · Read · **Live vs audit**（真实成交 vs 规则模拟对照）· **Trace**（feature/read/decision/audit key 可复制 + 版本 + 时间线）· `↻ 重跑 audit`（单点，必要时补 forward 数据）；
- **Performance** — 顶部数据集新鲜度（与 Decisions 共用：旧版本按 symbol 列范围 + 一键刷新）· KPI + equity（含时间刻度）· Decision quality（x=时间 · y=信心 · 气泡大小/颜色=盈亏 · 空心=未命中 TP/SL · **HOLD 默认隐藏**——图例显示 `HOLD（未下单）· N 个（已隐藏）`，勾「显示 HOLD」才画小灰点（r=2.6/半透明，压在底层）；Result 过滤时 HOLD 不参与）· **By strategy** 分解 · **By confidence** 分解（按 read 的 macro_confidence：decisions → orders → 已结算 → 胜率 / avg R / total R；HOLD 只计 decisions）· trades 表（含 Conf，P&L 列可点击排序）；
- **Run** —
  **Backtest 窗口**（按区间批量（From/To 规则一行提示：From 留空→最近 N 天；只填 To→以 To 为终点往前 N 天；只填 From→到当前；都填→固定区间；全量→忽略以上）：Symbol · 决策间隔（默认跟随 manifest；只有手动改过才覆盖——首次/深链预检不会再按默认 15m 错切）· 最近 N 天 / From-To（UTC ISO）/ 全量 · Strategies；URL 深链 `/run?symbol=XAUTUSDT&from=…&to=…&refresh=1` 会自动填范围+预检+滚到这里；→ **预检**（0 LLM：合法 ts、新建/复用 feature·read·decision、LLM 次数与预计耗时、**本次遍历口径**（read 新建 = LLM 次数；decision 本地重算 0 LLM）、raw 预热/窗口不足/缺 key 提示、**已有 decisions 范围 + 「填入已有范围」**、**旧版本不在本次窗口内时警告 + 「填入旧版本范围（N 个，0 LLM）」**、订单预估；勾全量且含未读 ts 时提示将新建 read N 次）→ **拉 raw**（只补缺、重叠跳过）→ **计算（read + decision）**（唯一 LLM；进度 `[i/N]`、输出实时、失败重试只补缺；状态栏取最新 `[i/N]` 进度行，`Stop` 可停，刷新页面自动续上进度）→ **审计**（带范围）→ **运行进化（窗口）**（把窗口 ts 填进 Evolution，并按下方 Evolution 的**当前模式**运行：网格搜索 0 LLM / LLM 复盘提议 1 次文本 LLM；**只出报告、不改配置**；运行/完成状态也显示在 Backtest 状态行）→ 顶部数据集概览（raw 跨度/decisions/orders/audits/新鲜度））；**Audit 区「最近审计」默认收起为一行摘要**（最近 10 条已定结果的 TP/SL/no_fill 计数 + 最新一条 + 查看；点「展开最近审计」看明细表；10 = 前端 `/api/audit-history?limit=10`，与后端默认一致/最大 200，无业务含义；摘要计数只统计这 10 条，全部统计见覆盖 tiles）；
  **Run once**（单决策点：预检会调几次 LLM / 复用什么 → 运行结果 + 链路 key + 最近决策「填回 ts」；界面不出现阶段编号）·
  **Audit**（状态徽章 audit 已最新/待审计 + 4 卡：已下单 / 已出结果（tp·sl·no_fill）/ 未定 / 待审计 + exit_policy hash；`运行 audit（全部）`/Stop + 实时进度；最近审计表：Time/结果/P&L R/策略/方向/Bars/查看）·
  **Run once（单点试算）**：已移出主流程、默认收起的调试工具（页面底部「单点试算（Run once · 调试用）」，与上方卡片留 16px；chevron 展开图标，不用 Run 菜单的 play 三角；展开才加载最近决策（最近 3 条 + 「全部决策 →」链接；不再固定 5 条））；**页面不再放「怎么读报告 · 口径速查」折叠**（跨区块口径见 `docs/backtest-sop.md`；各区块操作说明内联在 hint/tooltip）；只用于查某个 ts 会怎么决策（dry-run 不下单，已有 read 复用）。日常回填/进化用 Backtest 窗口 + Evolution。**Run 页面顺序**：Backtest 窗口 → Audit → Evolution → 单点试算（折叠）。

  **加载性能（2026-12-16）**：实测慢点不在页面/静态文件（`/run` 4ms、JS/CSS 2–3ms），而在：① `query.decision_rows` 每次全量读每 symbol 1409 个 decision + 1409 read + 1409 audit（~4200 个小 JSON，0.3–0.7s/次），被 health / gate / patches / dataset_status / audits_status / history / SSE 反复调用；② `/api/stream` 每 2s 在 async 生成器里**同步**调 health+gate（~1s）→ 阻塞事件循环、其它请求排队；③ 前端 boot 时 `BS.onConn` 与 `/api/health` 回调各加载一遍（patches×2、dataset×4、audits status×2、history×2）；④ `stages.audit`/策略 import 链经 `src.analyzer.__init__`/`read.py` 拉起 matplotlib（无字体缓存/只读 home 时冷启动 +15–20s）。已修：`decision_rows` 进程内缓存（签名 = 三目录**文件最大 mtime+数量** + exit hash + 路径；新产物/原地改旧文件/exit 变自动失效；warm 0.3–0.7s → 5–16ms；health/gate 0.5s → ~35ms；dataset_status 0.29s → ~50ms）；SSE 用 `asyncio.gather(asyncio.to_thread(health/gate))`；boot 去重；延迟导入 matplotlib（`analyzer.ChartGenerator` `__getattr__` + `read.py` 渲染时才 import）+ `src/__init__.py` 设置可写持久 `MPLCONFIGDIR`（默认 `~/.cache/binary-star/matplotlib`，失败回退临时目录）。改后**需重启 server** 生效。

  **Evolution**（两模式 tab：`网格搜索（0 LLM）`｜`LLM 复盘提议（1 次 LLM）`；共享 Symbol/Strategy/From-To/高级 `min_fills`·`min_fills_test`；**选择集块**：可用/总/旧版本跳过/窗口不足/train·test 已结算/门槛/exit_policy hash + **各策略 baseline 表**（产生 orders / 被选中 orders / fills / 胜-负 / total R / train·test fills；自动标 `可进化` / `数据不足` / `验收退化`——test fills < 门槛时验收退化，该策略 ACCEPTED 不可信，建议忽略；当前 Strategy 行高亮）+ **当前生效配置**（紧凑表：参数 / 生效值 / 来源（`global` 或 `覆盖`，悬停看来源文件与 schema 中文 doc）；策略参数 = global 默认 ⊕ 本 symbol 覆盖；exit = 仅本 symbol 生效值；apply 只写本 symbol）+ 样本偏少/样本脆弱提示 + **「刷新已有（N 个，0 LLM）」**（填 From/To=已有范围，不勾全量；避免全量误花 LLM）；网格编辑器（策略/exit；**无默认网格、初始为空**，网格模式至少填一个参数，空网格运行按钮禁用 + 点击提示）+ 候选数/模拟量预估；LLM tab：一行「同时评估当前网格（对照）」（默认不勾）+「ⓘ 证据范围」按钮（展开内容固定在整行下方、按钮不挪位；默认收起）+ 运行按钮（确认框注明 1 次 LLM / 范围 / 切分 / 只出报告）；**报告**：**LLM 诊断/网格说明**（自然语言卡片，非等宽行；不挤在 meta 里）+ **提议网格**（`参数 ∈ {…}` chips；「带入网格编辑器」= 复制到上方网格编辑器并切到网格 tab，只填编辑器、不自动运行/不改配置）+ **候选参数覆盖**（紧凑表：参数 / 候选值 / 类别 策略·exit，与生效配置表同款；未列出=保持当前；apply 跳过已是当前值的键）+ ACCEPTED/REJECTED/NO PROPOSAL + 已写回/未写回 + 来源 + **配置一致性**（当前配置 ≠ 评估时 → 显示差异并停用「应用采纳」；旧版报告 banner；已写回后被手改提示）+ 中文结论 + **KPI strip**（test total R Δ、成交/胜负、train、候选数/样本）+ 样本提示（`chosen（排名第 1 的候选）` 并给出基线成交数）+ 参数覆盖 + **基线 vs 候选**（train/test + 胜-负）对比表 + 候选排名（**默认收起**为一行标题+「展开候选排名」；展开后来源筛选、显示全部、test 仅 chosen、参数 doc tooltip、chosen 高亮 / 样本不足；切报告自动收起）+ 下一步；LLM 模式另有诊断 / 提议网格（`带入网格`）/ 被拒提议；**`ACCEPTED` 且配置一致时「应用采纳（写回配置）」**（写盘前先按 schema **二次校验** chosen/patch：未知键/类型/域/枚举不符 → 拒绝且不写任何文件；确认框列：作用域/影响 symbol/将跳过键；写后显示 old→new、新 hash、跳过键、**下一步**：仅当前 symbol 全量（策略变）/只审计（仅 exit 变）；其它 symbol 不变）+ 历史（`Time / 来源·策略 / Status / Reason / 操作`；Reason 显示**中文短结论**（不硬截断；原始英文 reason 放 tooltip），状态徽章、当前高亮、查看切换））；
  回测操作步骤见 [`backtest-sop.md`](backtest-sop.md)；
- **Logs** — **4 张健康卡**（纯信息卡，不点击/不自动滚动；只有 `异常` 卡的 error/warn 是按钮）：`状态`（只看 LIVE 运行中/未运行 + 服务启动/最近 live；版本/commit/数据根在侧栏，不重复）· `异常 · 窗口`（**error / warn 分开**各自可点，保留当前时间窗、再点取消；最近 error 摘要）· `LLM 读盘 · 窗口`（调用数 + 失败/**保守回退**/平均/最慢；保守回退=LLM 输出无法解析/不是 JSON→RANGE/HOLD，不算失败，tooltip 解释；最慢 ≥60s 显示为 m）· `最近任务`（**只显示最近一次 job**：kind/event + symbol + **rc 人话**（`成功（rc=0）` / `被强制停止（rc=-9 · SIGKILL）`=点 Stop / `被终止（rc=-15 · SIGTERM）`=服务退出时终止 / `被中断（rc=-2 · SIGINT）`）+ 年龄；不再混入「最近审计 written」——审计覆盖看 Audit 页 tiles、事件流 `AUDIT done` 行；`written`=该次 audit 新写入的 resolved 结果数）· 可读事件（全组件）· 按 `run_id` 聚合批量事件 · 时间窗（默认 24h / 最近一次 run / 全部）· `/logs?symbol=…&component=…` 直达；**自动刷新默认关闭**（手动「刷新」；勾选后每 10s、页面不可见时暂停、选择记 localStorage；实测 `/api/logs?limit=5000` ≈12–38ms / 709KB，默认关主要省无谓重渲染不跳表，CPU 节省有限）；**整页拉 `limit=5000`**（API max 2000→5000）与 summary 的 `read_logs(limit=5000)` 同源 → 修「error 97 点开全部 0」：之前页只拉最近 1000 行、errors 在更早位置，且点 error 卡还把时间窗清成全部；现在点 error/warn 保留当前窗口并切换 level（实测 24h：summary 97/3 == 本地筛选 97/3；24h 窗口 97 errors/3 warnings）；**日志路径跟随当前数据根**（`backtest/logs/app.jsonl` / `data/logs/app.jsonl`）；**网络失败自动重试（3s，显示上次成功时间与「立即重试」）**，恢复后自动补拉；**渲染/数据形状错误与服务断连分开提示**（`日志渲染失败（不是服务问题）`，不自动重试）；`strategies` 字段兼容 list 与逗号字符串（job start 曾触发 `(r.strategies||[]).join is not a function` → 已修）；
- **Tools** — 仓位计算（Symbol 精度/最小下单量 + 「从最新决策带入」）。
- **全局 UX（2026-12-15 第二轮；2026-12-16 调整）**：sticky 运行条（见上）；侧栏 = 品牌 + `v版本`、数据根 pill、**运行代码短 commit pill**（8 位；tooltip 完整 hash + 版本；重启后更新）、`时区 NZ`；**不再显示「回测最新决策 N 前」/loop 新鲜度**（数据新鲜度看 Backtest 概览与 Decisions 旧版本横幅；`backtest` 根的「14h 前」易被误读成故障）；导航重排为 Live / Run / Decisions / Performance / Tools / Logs 并带 `aria-current`；跳过链接「跳到主内容」；状态行 `aria-live`、tab `role=tablist/tab + aria-selected`、表单 `<label for>`；动作图标用 inline SVG（不再用 emoji 当图标）；对比度 token 微调（muted `#7f90a8`、bear `#e96a5e`，AA ≥4.5）；`prefers-reduced-motion` / `:focus-visible` 保留。

## 6. 执行循环

### CLI（dry-run，有限 tick）
```bash
python3 -m src.execution.loop XAUT --strategies vp_trend,vp_range --ticks 3
```

### Dashboard Live Loop（推荐）
`/live` → "Live Loop" 面板：
- 输入 cap（默认 100 USDT）/ risk（默认 1 USDT），勾选 dry-run；
- Start/Stop；运行态落盘 `data/<SYMBOL>/live/loop_state.json`（含 `last_decision`、`events`）；
- Gate 默认每 15m（新蜡烛收盘）决策；决策走同一个 `run_one`（写 feature/read/decision），`decision_key` 进入持仓 meta → 平仓写 `live/trades.jsonl`（引用 `decision_key`）；
- 持仓管理每 tick 都跑 ExitPolicy。

**live 下单**（取消 dry-run）走 `MarginOrderExecutor(manual_balance_usdt=cap, risk_per_trade_override=risk)`。
⚠️ live 路径尚未在真实交易所验证过——先用 dry-run 跑通，再切 live 并盯首单。

## 7. 关键约定

- **不要手工改 `data/` 里的 artifact**（key 是输入寻址的）；要改就改配置/代码后重跑对应 stage；
- **换窗口/指标 = 改 `distill.yaml`** → 新 `distill_version` → 新 feature → **read 全量重调（贵）**；先 `read --dry-run`；
- **派生前段/最新段自动补齐**（history）：向前回填 raw（如 43 天）或新 ts 时，OI/LS/funding 若未覆盖 `max(start, now−29.4d)..now` 会补拉（OI/LS ~30 天限制）→ 受影响 ts 的 read key 会变、需要重读（只影响最新几条；见 backtest-sop 大窗口回填）。
- **换策略参数**只影响 decision（零 LLM）；**换 exit 参数**只影响 audit（零 LLM）；
- **换周期（1h/15m）**会与 manifest 冲突 → 新建数据根；
- **backup**：`read/` + `patch/` + `logs/`（见 `data-sop.md §5`）；
- **审计口径**：`hold` 无 audit；`open`（成交未触 TP/SL）与 `pending`（数据不够）不落盘；`no_fill` 需 `fill_window` 走完（8 根 micro）；
- **实盘**：新 loop 默认 dry-run；接真实 executor 前必须先 testnet/paper 验证。

## 8. 配置速查

| 文件 | 负责 | 谁读 |
|---|---|---|
| `system.yaml` | data（root/quote/timeframes/`grid_step`/derive）+ network + **llm**（`provider/model/base_url/api_timeout_seconds` + `advice.{temperature,max_output_tokens,thinking}`） | store/paths、store/history、store/manifest、stages、execution、ai_factory、pipeline/read、pipeline/evolution |
| `distill.yaml` | `window`（macro_bars/micro_bars）+ 指标参数 / regime 阈值 | store/history.window_at、pipeline/distill |
| `execution.yaml` | `exit_policy` 默认 + `taker_fee_rate` + `pending_timeout_macro_bars`（挂单等成交窗口） | execution/exit_policy、executor、stages/audit、dashboard/tools |
| `visual.yaml` | 图表样式（图是 read 输入的一部分 → 进 `visual_hash`） | pipeline/chart、store/keys |
| `prompts/market_read.md` | LLM 读盘 prompt（进 `prompt_hash`） | pipeline/read、store/keys |
| `strategies/<name>/config.yaml` | 策略参数 **global 默认**（新 symbol 用；手动改）；进 `strategy_hash`（无 symbol 覆盖时） | strategies/base |
| `strategies/<name>/symbols/<SYMBOL>.yaml` | 该 symbol 的**策略参数覆盖**（只写差异键；「应用采纳」只写这里；可写 `enabled: false` 单独关掉该 symbol 的某策略；`allowed_macro` 需手动改）；生效值 = global ⊕ 覆盖 → 进该 symbol 的 `strategy_hash` | strategies/base、stages/common、pipeline/symbol_strategy_patch |
| `symbols/<SYMBOL>.yaml` | 精度/数量/滑点 + `exit_policy` 覆盖 | pipeline/symbol_config |

**改哪个** → 影响哪一层（零/贵）：
- 指标/窗口/regime → `distill.yaml`（**贵**：read 全重调）；
- prompt / visual → `prompts/` / `visual.yaml`（**贵**：read 全重调）；**模型** → `system.yaml → llm.model`（**贵**：model 在 read_key 里 → 全量重读；旧 read 保留、切回可复用）；
- **LLM 运行/提议参数** → `system.yaml → llm.*`（**便宜/零影响**）：`base_url`、`api_timeout_seconds`（不进任何 key）；`llm.advice.{temperature, max_output_tokens, thinking}` 只影响进化提议（提议不按 key 复用）→ **不触发重读、不改变已有 read/decision**；
  - **read 采样参数是代码常量**（`src/pipeline/read.py`: `READ_TEMPERATURE=0.3`、强制 JSON、thinking 关、max_tokens 用 API 默认）——不进 config、不进 read_key；要改必须同步 bump `keys.READ_VERSION`（或以后启用 `read_params_hash` 方案，当前未启用）；
  - 删除 Gemini：`src/infrastructure/ai/gemini_adapter.py`、`google-genai` 依赖、`GEMINI_API_KEY` 已移除；`AIFactory` 仅支持 deepseek（未知 provider 报错）；保留 `AbstractAIClient`/`VisualMode`/`_openai_utils`（DeepSeek 多模态在用）。
- 策略 → `config/strategies/<name>/symbols/<SYMBOL>.yaml`（仅该 symbol；或 `config.yaml` 全局默认，影响所有无覆盖 symbol）（便宜：只重跑 decision/audit）；
- exit → `execution.yaml → exit_policy`（默认）或 `symbols/<SYMBOL>.yaml → exit_policy`（覆盖）（便宜：只重跑 audit）；
- 网格步长 → manifest 的 `default_grid_step`（或 `--step` 临时覆盖）。

**合并**：每层只读自己的文件（无全局合并）；`load_exit_policy(symbol=...)` 以 `execution.yaml` 为 base、逐键被 `symbols/<SYMBOL>.yaml` 覆盖。

**注释安全性（改注释会不会变 hash）**：`strategies/*/config.yaml`、`strategies/*/symbols/*.yaml`、`symbols/*.yaml`、`execution.yaml`、`visual.yaml`、`distill.yaml` 都是**按解析后的值** hash（`strategy_hash` / `exit_policy_hash` / `visual_hash` / `distill_version`）→ 改注释安全；`prompts/market_read.md` 是**按原文** hash → 改注释/格式也会变 `prompt_hash` → 新 `read_key`（要重读）；`schema.yaml` 不参与任何数据 key（只影响网格/提议/apply 校验与 UI 文案）→ 注释安全；`system.yaml` 不进任何 key（只影响 data/llm 行为）→ 注释安全。**特例**：`system_version`（health.system_hash，仅展示）对 `distill.yaml` 是**原始字节** hash → 改 `distill.yaml` 注释会改 system_hash（不影响数据 key）；所以本次清理为保持 system_hash 不变没动 `distill.yaml`。

**timeout 语义**（回测与 live 统一）：`pending_timeout_macro_bars`（默认 2）= 限价单最多等 2 根 macro bar（2h = 8 根 15m micro bar）；没等到 → 撤单（回测 `no_fill` / live `entry_timeout`）。**成交后不设 timeout**，由 SL/TP + ExitPolicy 结束；数据走完仍未出场 → `open`（未决；不写 audit，补足数据后重跑 audit 重算）。

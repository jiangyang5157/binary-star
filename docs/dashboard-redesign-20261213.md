# Dashboard 重设计（从零）— 设计稿 v1

> 状态：**已切换完成**——v2 现为唯一 dashboard（路由无 `/v2` 前缀：`/` `/live` `/decisions` `/performance` `/tools` `/run`），v1 页面与静态资源已删除。认证（共享口令）与旧 user/permission 删除均已落地。
> 日期：2026-12-13 · 作者：lead（AI）
> 配套 mockup：`docs/mockups/`（静态 HTML，双击可看）

---

## 0. 这份文档解决什么

现有 dashboard 是"一个交易机器人 + 一个演化系统"的操作台，但**信息架构是拼出来的**：三个阶段各加一个页面，导航只有三个入口，真正重要的"为什么没交易"被藏在数据里。

本文**完全重新设计**：先审计现状，再从产品本质（谁、为什么、看什么、做什么）出发，定义新的信息架构、交互、设计系统，最后给出与现有技术栈对齐的实施路径和 API 变更建议。

---

## 1. 现状审计

### 1.1 页面与路由

（v1 已删除，以下为切换后的路由。）

| 路由 | 模板 | 实际内容 |
|---|---|---|
| `/` | `overview.html` | 健康四格 + 持仓条 + Activity 流 |
| `/live` | `live.html` | 控制条 + 每个符号一张卡（gate / sparkline / 持仓 lane / 探测器表） |
| `/decisions` | `decisions.html` | 决策列表（筛选 + 分页） |
| `/decisions/{file}` | `decision.html` | 决策详情（Pipeline trace / 图表 / 上下文） |
| `/performance` | `performance.html` | KPI / 权益曲线 / 决策质量气泡图 / 交易表 |
| `/tools` | `tools.html` | 仓位计算器（只读） |
| `/run` | `run.html` | 会话 / 回测 / 审计（写操作） |

导航 6 项：Overview / Live / Decisions / Performance / Tools / Run。

### 1.2 数据源与现有 API

| 数据 | 文件 / 端点 | 现状用途 |
|---|---|---|
| 会话 `*.json` | `data/prod/sessions/`、`GET /api/v2/sessions`、`GET /api/v2/decisions/{file}` | 决策列表 + 详情（Pipeline trace） |
| 审计 `*.json` | `data/prod/audits/`（`GET /api/trades`、`GET /api/performance` 读取） | 结果、MFE/MAE、forensics |
| 绩效 | `GET /api/performance` | 净值、胜率、回撤、Calmar、权益曲线 |
| 交易账本 | `GET /api/trades` | 结果表 |
| 健康 / 门控 | `GET /api/v2/health`、`GET /api/v2/gate`、`GET /api/v2/stream`（SSE） | 健康四格、Gate 卡、实时推送 |
| 活动流 | `GET /api/v2/events` | 最近 wake / decision / audit |
| sniper 状态 | `GET /api/sniper/status`（`.sniper_state.json`） | 运行/停止、符号、资金上限、风险 |
| 脉冲快照 | `.sniper_pulse_history.json`、`GET /api/v2/pulse-history` | 每符号 confluence / threshold / 方向 / 信号 |
| 运行态 | `POST /api/sniper/start|stop`、`/api/session/run|stop|run-status`、`/api/backtest/*` | 控制 |
| 审计任务 | `POST /api/v2/audits/run`、`GET /api/v2/audits/status` | 后台审计（写操作） |
| 计算器 | `POST /api/tools/qty` | 仓位计算 |

### 1.3 关键问题（按严重度）

| # | 问题 | 影响 |
|---|---|---|
| 1 | **"为什么没交易"无法一眼回答** | 用户必须翻 `sniper.log` 或 `.sniper_pulse.json` 才知道是 confluence 不够、还是信号数不够、还是冷却中 |
| 2 | **没有全局健康态** | daemon 是否在跑、数据是否在更新、watchdog 是否正常、连接是否正常——都没有统一入口 |
| 3 | **导航缺失** | 会话/审计详情页没有列表入口；3 个导航项无法表达 5 类任务 |
| 4 | **职责混杂** | Live 页同时是"监控"和"控制台"；Development 页混了计算器（只读工具）+ 新建会话（写）+ 回测（写） |
| 5 | **术语过时** | `debate` / `critic_impact` / `Binary Star debate` 残留文案（已随 schema 重构全部清除） |
| 6 | **数据密度失控** | 表格列多、KPI 孤岛、图表独立、缺少层级（summary → detail） |
| 7 | **状态反馈弱** | 长任务只有进度条；错误无 correlation id；空态只写"No records" |
| 8 | **只有暗色主题** | 无可切换；token 未成体系（散落的 `--bg-*`、badge 颜色） |
| 9 | **无响应式承诺** | 表格在窄屏直接溢出 |
| 10 | **i18n 与实现脱节** | 部分 key 已无对应 UI；动态文案拼接无法翻译 |

---

## 2. 产品本质与设计目标

### 2.1 用户与访问模型（单操作员）

**决定：彻底放弃 user / permission 矩阵。** 删除 `config/auth/users.json`、`permission_gated` 锁定面板、按角色的权限校验——dashboard 只有一个用户（你本人），所有页面与操作对自己的眼睛同样可见。

| 项 | 决定 |
|---|---|
| 用户 | 单操作员，无多角色、无按用户分权限、无锁定面板 |
| 写操作 | 直接可用（启动/停止 sniper、跑会话、回测、审计） |
| 只读 | 与写操作同等可见，不做区分 |
| 认证 | **已定：共享口令**（`DASHBOARD_TOKEN` + HTTP Basic）。已实现；未设置时等价于本机无密码 |

> ⚠️ **安全前提**：dashboard 若经 ngrok 暴露，去掉权限后任何人拿到 URL 都能控制机器人。所以"删权限"必须二选一：同时加一个最小口令门，或保持只监听 `127.0.0.1`。

### 2.2 核心任务循环（操作员的一天）

```
① 健康吗？ ──→ ② 为什么(没)在交易？ ──→ ③ 做了什么？ ──→ ④ 表现如何？
      ↑                                                              │
      └──── ⑥ 改进了吗？ ←── ⑤ 调整/测试（回测、审计、参数）←────────┘
```

**设计的第一原则：让 ① 和 ② 在 5 秒内可回答。** 其余页面服务于 ③④⑤⑥。

### 2.3 设计原则

1. **先结论，后证据**：卡片先给判定（SLEEPING / BLOCKED / WOKE），点开才看信号明细。
2. **每个"没有"都有原因**：不交易、没回测、没审计——都必须在 UI 里说清原因和下一步。
3. **一个视图一个主任务**：控制与只读分离；写操作集中、明确、可确认。
4. **数字带上下文**：单位、阈值、时间窗口、样本量，永远与数字同框。
5. **渐进披露**：概览 → 展开 → 抽屉 → 详情页，四层，不一次性倾倒。
6. **诚实**：模型只做分类、价格由 Python 算——UI 要让人看得见这条链（pipeline trace）。

---

## 3. 新信息架构

### 3.1 全局外壳

```
┌────────────────┬──────────────────────────────────────────────────────────────────┐
│ ◈ BinaryStar   │ ● RUNNING 2h13m   ⛁ pulse 12s   ⚠ 0   │ OBSERVE $500 1% │ 中/EN ⌘K 🔔│
│ [data/prod]    ├──────────────────────────────────────────────────────────────────┤
│                │                                                                  │
│ ◉ Overview     │   （页面内容）                                                    │
│ ○ Live         │                                                                  │
│ ○ Sessions     │                                                                  │
│ ○ Performance  │                                                                  │
│ ○ Tools        │                                                                  │
│                │                                                                  │
│ ────────────── │                                                                  │
│ ● RUNNING      │                                                                  │
│ $500 · 1% risk │                                                                  │
│ v26.12.12      │                                                                  │
└────────────────┴──────────────────────────────────────────────────────────────────┘
```

- **左侧栏（常驻，216px；可折叠为 56px 图标栏）**：顶部品牌 + 环境；中部 5 项导航（选中项左侧 2px 金色指示条）；底部常驻**运行态摘要**（daemon 状态/运行时长、权益、风险模式、版本）。
- **主列顶部细状态条（52px）**：脉冲新鲜度、错误计数、风险模式与上限、语言切换、命令面板 `⌘K`、通知铃。
- **导航 6 项**：Overview · Live · Decisions · Performance · Tools · Run。
- **移动端（<900px）**：侧栏收进抽屉（汉堡按钮），主列占满宽度。
- **通知抽屉**（右侧滑出）：wake / 开仓成交 / veto 拦截 / 审计完成 / 错误，带时间与跳转。

### 3.2 Overview（指挥中心，默认页）

**职责**：5 秒内回答"健康吗、在交易吗、为什么没交易"。

```
┌─ Health ────────────────────────────────────────────────────────────────┐
│ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐                     │
│ │ Daemon   │ │ Market   │ │ Risk     │ │ Equity   │                     │
│ │ RUNNING  │ │ CONNECTED│ │ OBSERVE  │ │ $500.00  │                     │
│ │ 2h13m    │ │ 2.0m ago │ │ 1% / $5  │ │ today 0% │                     │
│ └──────────┘ └──────────┘ └──────────┘ └──────────┘                     │
├─ Gate board（按符号） ───────────────────────────────────────────────────┤
│ ┌───────────────────────────────┐ ┌───────────────────────────────┐     │
│ │ BTCUSDT   $47,984  ATR 260    │ │ XAUTUSDT  $3,709  ATR 1.44    │     │
│ │ regime: SQUEEZE               │ │ regime: RANGING               │     │
│ │ confluence ▓▓▓░░░░░░░ 0.11    │ │ confluence ░░░░░░░░░░ 0.00    │     │
│ │ threshold 0.27                │ │ threshold 0.34                │     │
│ │ ⛔ BELOW_THRESHOLD            │ │ ⛔ BELOW_THRESHOLD            │     │
│ │ sources: flow○ size○ energy○ │ │ sources: flow○ size○ energy○  │     │
│ │          structure○ position●│ │          structure○ position○ │     │
│ │ cooldown: —   [Why?]          │ │ cooldown: —   [Why?]          │     │
│ └───────────────────────────────┘ └───────────────────────────────┘     │
├─ Active position / session（有则显示）──────────────────────────────────┤
│ BTCUSDT LONG · entry 47,800 · TP 49,000 · SL 47,300 · RR 2.4 · 保护 ✓   │
├─ Recent decisions（最近 5 条）──────────────────────────────────────────┤
│ 16:11 BTCUSDT BEARISH · dle · conf 62 · BLOCKED(1/3) · —                │
│ 15:58 XAUTUSDT NEUTRAL · — · 0 · NO SETUP · —                           │
├─ Quick actions ─────────────────────────────────────────────────────────┤
│ [+ Run session]  [Start/Stop sniper]  [Qty calculator]  [Backtest]      │
└─────────────────────────────────────────────────────────────────────────┘
```

**Gate board 是 hero**：它把"为什么没交易"变成一个可视组件：

| 元素 | 数据 | 交互 |
|---|---|---|
| confluence 条 | `confluence_score` vs `threshold` | hover 显示分数/阈值 |
| 判定徽章 | `gate_result` + `gate_reason`（BELOW_THRESHOLD / MIN_ACTIVE_SIGNALS / COOLDOWN_BLOCK / WOKE / NO_DATA） | 点开 → `Why?` 抽屉 |
| 来源 chips | `sources[]`（flow/size/energy/structure/positioning） | 高亮激活来源 |
| 冷却 | cooldown 剩余 | 倒计时 |
| Why 抽屉 | 完整 `signals[]`（type/strength/direction/is_active/decay）+ 近 20 pulse 迷你图 | — |

### 3.3 Live（深度监控 + 控制）

```
┌─ Symbol tabs: [BTCUSDT] [XAUTUSDT] ─────────────────────────────────────┐
│ ┌─ Gate detail ───────────────────────┐ ┌─ Sniper control ──────────────┐│
│ │ regime states: IS_SQUEEZE ●       │ │ Symbols   [BTC,XAUT]          ││
│ │                                   │ │ Mode      [Observe|Trade]     ││
│ │ confluence ▓▓▓░░░░░░░ 0.11/0.27   │ │ Risk %    [ 1 ]               ││
│ │                                   │ │ Cap USDT  [ 500 ]             ││
│ │ Detector          Src   Dir  Str  │ │ [Start] [Stop]                ││
│ │ cvd_momentum      flow  —    R    │ │                               ││
│ │ cvd_divergence    flip  +    F    │ │ Health: uptime 2h13m          ││
│ │ large_trade       size  —    R    │ │ last pulse 12s · watchdog ok  ││
│ │ volatility_surge  energy—    R    │ │ errors 0                      ││
│ │ boundary_test     struct—    R    │ └───────────────────────────────┘│
│ │ positioning       pos   −    F    │                                  │
│ └───────────────────────────────────┘                                  │
│ ┌─ Pulse history（近 60 pulse）──────────────────────────────────────┐ │
│ │ confluence 折线 + threshold 带 + WOKE 标记 + cooldown 阴影          │ │
│ └────────────────────────────────────────────────────────────────────┘ │
│ ┌─ Live events（可筛选）─────────────────────────────────────────────┐ │
│ │ 16:11 GATE BLOCKED MIN_ACTIVE_SIGNALS 1/3 · BTCUSDT                │ │
│ └────────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────────────┘
```

### 3.4 Decisions（决策列表 + 详情）

**列表**：筛选（符号、方向、模板、判定、结果、时间、置信度）+ 密集表 + 行点击打开详情。

| 时间 | 符号 | 方向 | 模板 | 置信度 | RR | 判定 | 结果 | P&L |
|---|---|---|---|---|---|---|---|---|

**详情**（核心：把"不幻觉"的链路可视化）：

```
┌─ Header ────────────────────────────────────────────────────────────────┐
│ XAUTUSDT · 2026-11-05 03:39 · BULLISH · dle_mean_reversion · conf 72    │
│ 判定: TRADED   结果: TP HIT   +1.8%   [← 列表]  [原始 JSON]             │
├─ Decision ──────────────────────────────────────────────────────────────┤
│ entry 3,707.5 · TP 3,760.0 · SL 3,690.0 · RR 2.45 · 预计持有 6h         │
├─ Pipeline trace ────────────────────────────────────────────────────────┤
│ ① Observer      ✅ POC 3,690 / VAH 3,730 / VAL 3,660 / ATR 1.61         │
│ ② Classifier    ✅ BULLISH · dle_mean_reversion · "价格回到价值区下沿"   │
│ ③ Geometry      ✅ anchor 3,690 → entry 3,707.5（距价 0.8 ATR）         │
│ ④ Veto chain    ✅ V1 DATA · V2 GEOM · V3 FLOW · V4 STRUCT · V5 ENERGY   │
│ ⑤ Math check    ✅ VERIFIED（RR / ATR / 结构遮蔽）                      │
│ ⑥ Confidence    ✅ 72 = RR 30 + anchor 22 + data 12 + temporal 8        │
│ ⑦ Executor      ✅ OTOCO 已挂单 · Guardian 保护中                       │
├─ Charts ────────────────────────────────────────────────────────────────┤
│ [macro 1h] [micro 15m]（叠加 entry/TP/SL 线与 POC/VAH/VAL）             │
├─ Observation / Outcome / Raw JSON（折叠）───────────────────────────────┤
```

### 3.5 Performance

```
┌─ KPIs ──────────────────────────────────────────────────────────────────┐
│ Net P&L  Win rate  Expectancy(R)  Max DD  Fill rate  Avg RR  n=238       │
├─ Equity curve（含回撤阴影、时间窗口切换 7d/30d/all）────────────────────┤
├─ Decision quality ──────────────────────────────────────────────────────┤
│ confidence vs outcome 气泡图 + "只交易 conf ≥ X 的累计曲线"（现有功能）  │
├─ Breakdown（模板 / regime / 符号 / 方向）───────────────────────────────┤
├─ Trade log（密集表 + CSV 导出）─────────────────────────────────────────┘
```

### 3.6 Tools（只读工具）

```
┌─ Calculators ───────────────────────────────────────────────────────────┐
│ Position size: direction / entry / SL / TP / risk(USDT) → qty, RR       │
├─ Data ──────────────────────────────────────────────────────────────────┤
│ 图表查看、原始 JSON 折叠查看、CSV 导出                                   │
├─ Advanced（折叠）───────────────────────────────────────────────────────┤
│ 参数扫描结果、数据清理（脚本说明 + 复制命令）                            │
└─────────────────────────────────────────────────────────────────────────┘
```

### 3.7 Run（写操作）

```
┌─ Session ───────────────────────────────────────────────────────────────┐
│ Run session: symbol → 进度 → 结果摘要（跳转 Decision 详情）             │
├─ Backtest ──────────────────────────────────────────────────────────────┤
│ 单时间戳 / 日期范围 · samples → preview → run → 结果列表 → 跳转详情     │
├─ Audit ─────────────────────────────────────────────────────────────────┤
│ 对未审计决策批量跑审计 → 进度 → 结果                                     │
└─────────────────────────────────────────────────────────────────────────┘
```

> 写操作一律二次确认；移动端同样可用。

---

## 4. 关键流程

### 4.1 "为什么没交易？"（最高频）

```
Overview gate card（3 秒判定）
  └─ 点 [Why?] → 右侧抽屉：confluence 拆解 + 每信号 strength/direction/decay
       + 近 20 pulse 折线 + 精确原因（BELOW_THRESHOLD 0.11<0.27 / MIN_ACTIVE 1<3 / COOLDOWN 12m）
       └─ 抽屉底部：[打开 Live] [查看最近会话]
```

### 4.2 启动/停止实盘

```
Overview [Start sniper] → 确认对话框（符号、模式、风险、上限、影响）
  → 顶栏状态点变 RUNNING（乐观更新 + 200ms 后以 /api/sniper/status 校准）
  → toast "Sniper started · 2 symbols · TRADE"
停止：确认对话框写明"若有未平仓，Guardian 仍会保护"→ 停止。
```

### 4.3 跑一次回测

```
Tools → Backtest：symbol → 模式（单点/范围）→ samples → [Preview]（列出样本时间）
  → [Run] → 进度条 + 实时日志行 → 完成 → 结果表 → 点行跳转 session/audit 详情
```

### 4.4 复盘一笔交易

```
Sessions 列表（筛选 outcome=TP）→ 点行 → 详情 Pipeline trace
  → 看 ④ Veto 与 ⑥ Confidence → 若异常，[复制 JSON] 或 [用此参数开回测]
```

---

## 5. 设计系统

### 5.1 设计令牌

| 组 | 令牌 | 值 |
|---|---|---|
| 背景 | `--bg-base` / `--bg-surface` / `--bg-elevated` / `--bg-inset` | `#0b0f16` / `#131a24` / `#1a2432` / `#0d131c` |
| 边框 | subtle / strong | `#233043` / `#324258` |
| 文本 | primary / secondary / muted / inverse | `#e6edf5` / `#9fb0c4` / `#6f8098` / `#0b0f16` |
| 语义 | bull / bear / neutral / warn / danger / info | `#3fb968` / `#e2574c` / `#8a9bb0` / `#d9a23a` / `#e2574c` / `#4a8fe0` |
| 品牌 | gold | `#d4a348` |
| 字体 | UI / 数字 | Inter / JetBrains Mono（`font-variant-numeric: tabular-nums`） |
| 字号 | 11 / 12 / 13 / 14 / 16 / 20 / 24 / 32 | 行高 1.2–1.6 |
| 间距 | 4 / 8 / 12 / 16 / 24 / 32 / 48 | 8 的倍数为主 |
| 圆角 | sm / md / lg | 6 / 10 / 14 |
| 阴影 | card / pop | `0 1px 2px rgba(0,0,0,.4)` / `0 8px 24px rgba(0,0,0,.5)` |
| 动效 | fast / base | 120ms / 180ms `ease-out`；尊重 `prefers-reduced-motion` |

#### 5.1.1 对照：UI UX Pro Max 的建议（已评估）

用 `ui-ux-pro-max` 的设计系统生成器针对 "internal trading operations dashboard" 跑了一遍，几处值得吸收、几处明确不采用：

| 维度 | 它的建议 | 我们的决定 |
|---|---|---|
| 背景 | OLED 近黑 `#020617` + card `#0E1223` | 保留我们的 `#0b0f16 / #131a24`（长时间盯盘更柔和），只吸收"背景→卡片→浮层"的分层思想 |
| 强调色 | 绿色 `#22C55E` 作 CTA/accent | **不采用**：交易语境里绿色=涨，作通用强调会误读；保留**金色**品牌色，绿/红只表语义 |
| 语义角色 | shadcn 风格角色令牌（primary / card / muted / border / ring …） | **吸收**：在调色板之上加一层**语义角色别名**，为将来主题化留口子 |
| 焦点环 | 独立 `--color-ring` token | **吸收**：新增 `--ring` + 统一 `:focus-visible` |
| 字体 | Fira Code + Fira Sans | 保留 Inter + 等宽（数字 `tabular-nums`） |
| 图标 | 不用 emoji，用 SVG（Heroicons / Lucide） | **吸收**：实现阶段统一 SVG；mockup 里的 ▶/⏹/🔔 只是占位 |
| 外壳 | App Shell：侧边栏 + 可筛选数据表 + 详情面板 | **待讨论**：见 §8 新增问题 |
| 图表 | 蜡烛图用实心/空心区分涨跌、**不靠颜色**；a11y 降级为可排序 OHLC 表 + 键盘缩放；实时需 Canvas，同屏 ≤500 根；库选 Lightweight Charts / ApexCharts；KPI 用 bullet chart | **吸收**：图表与 `StatTile` 按此调整（加目标刻度、形状区分、a11y 降级） |

### 5.2 组件清单

| 组件 | 状态 | 说明 |
|---|---|---|
| `StatusPill` | running/stopped/error/idle | 状态点 + 文案，顶栏与卡片复用 |
| `StatTile` | 有值/加载/空/异常 | 大数字 + 标签 + 副信息（窗口/样本） |
| `GateMeter` | 0–1 分数 vs 阈值 | 分段条 + 阈值标记 + 数字 |
| `SourceChips` | active/inactive | 5 类来源，图标 + 是否激活 |
| `VerdictBadge` | WOKE/BLOCKED/NEUTRAL/NO_DATA | 颜色 + 图标 + 原因短标签 |
| `EquityChart` | — | 折线 + 回撤阴影 + 窗口切换 |
| `Sparkline` | — | 近 N pulse confluence |
| `DataTable` | 排序/筛选/空/加载/错误 | 密集、sticky 表头、行 hover、行内操作 |
| `Drawer` | 左/右 | 详情、Why?、通知 |
| `Modal` | confirm/destructive | 危险操作二次确认 |
| `Toast` | success/error/info | 异步结果 |
| `FormField` | default/focus/error/disabled/help | 标签 + 输入 + 错误 + 帮助 |
| `SegmentedControl` | — | 模式切换（Observe/Trade、单点/范围） |
| `Tabs` | — | 页面内分区 |
| `EmptyState` | — | 插图/图标 + 一句原因 + 主行动 |
| `Skeleton` | — | 内容加载占位 |
| `CodeBlock` | 折叠/复制 | 原始 JSON、命令 |

### 5.3 交互模式

- **渐进披露**：卡片 → 展开 → 抽屉 → 页面。
- **乐观更新 + 校准**：控制操作立即反馈，随后以服务端状态覆盖。
- **空态必有原因+行动**：如"还没有审计结果 — 去 Performance 跑一次审计"。
- **错误必带重试与关联 ID**：便于对日志。
- **键盘**：`⌘K` 命令面板；`/` 聚焦搜索；`Esc` 关闭抽屉。
- **破坏性操作**（停 daemon、平仓）：二次确认，写明后果。
- **实时**：状态/脉冲用 SSE 推送（`/api/stream`），断线降级为 5s 轮询，顶栏显示"重连中"。

### 5.4 响应式与可访问性

- ≥1280 桌面 12 列；900–1280 8 列；<900 侧栏收进抽屉、单列；<640 表格转卡片。
- **移动端完整可用**（含写操作）：触摸目标 ≥44px；破坏性操作（停 daemon、平仓）必须二次确认；<640 表单改全宽单列。
- 文本对比 ≥ 4.5:1，UI 元素 ≥ 3:1；焦点环可见；状态不只靠颜色（图标 + 文案）。
- `aria-live` 播报状态变化；`prefers-reduced-motion` 关闭动画。

### 5.5 i18n

- 保留 zh/en；数字/日期/百分比用 `Intl`；禁止字符串拼接；复数用 ICU 风格。
- 导航、状态、空态、错误全部走 key；术语表固定（如 `SLEEPING / BLOCKED / WOKE` 不翻译成句子）。

---

## 6. 数据与 API 变更建议

| 新增/变更 | 目的 | 说明 |
|---|---|---|
| `GET /api/system/health` | 顶栏健康 | daemon 状态/运行时长、脉冲年龄、watchdog、连接、错误计数、版本 |
| `GET /api/gate/{symbol}` | Gate 卡/Why | 统一返回 conf/threshold/sources/signals/gate_result/gate_reason/cooldown/regime states |
| `GET /api/gate/{symbol}/pulses?n=60` | 迷你图 | pulse 历史（confluence/threshold/woke） |
| `GET /api/sessions?limit&cursor&symbol&outcome&template` | Sessions 列表 | **当前缺失**；从 `sessions/` 目录扫描 + 摘要 |
| `GET /api/performance?window=7d|30d|all` | 绩效窗口 | 现有端点的扩展 |
| `GET /api/events?since=` | 通知抽屉/实时日志 | 结构化事件（wake/order/veto/audit/error） |
| `GET /api/stream`（SSE） | 实时 | 推送 health/pulse/events；降级轮询 |
| `PATCH /api/sniper`（可选） | 热改模式/风险 | 免重启切换 OBSERVE/TRADE |

> 原则：**不新增数据源**，只把已有文件/状态暴露成 UI 需要的形状；写操作沿用现有端点。

---

## 7. 实施计划（与现有栈对齐：FastAPI + Jinja2 + 原生 JS）

| 阶段 | 内容 | 产出 | 风险 |
|---|---|---|---|
| **P0 骨架** | 新外壳（侧栏/导航/令牌/组件）、`/v2` 预览路由 | 已实现 | 低 |
| **P0b 认证** | 共享口令 `DASHBOARD_TOKEN`（HTTP Basic，单密码无账号） | 已实现 + 5 个测试 | 低 |
| **P1 指挥中心** | Overview（health + gate board + 最近决策） | `/api/system/health`、`/api/gate/{symbol}` | 中（新端点） |
| **P2 监控** | Live（gate 详情 + 控制 + 实时日志） | SSE 或轮询 | 中 |
| **P3 复盘** | Sessions 列表 + 详情（Pipeline trace） | `/api/sessions` | 中 |
| **P4 绩效** | Performance（窗口、拆解、导出） | 扩展 `/api/performance` | 低 |
| **P5 工具** | Tools 合并（计算器/会话/回测）、命令面板 | — | 低 |
| **P6 切换** | 旧页重定向到新页，删除死模板 | — | 低 |

**迁移策略**：已完成 `/v2/*` 灰度 → 删除 v1 页面与资源 → 路由去 `/v2` 前缀（v2 即主界面）。

**按 §8 决策的增补**：P1 加 `GET /api/stream`（SSE）；P3 新增 `GET /api/v2/sessions`；P5 把 `/development` 拆为 Tools + Run；术语文案（Decision / Review）随 P1/P3 落地。

**认证清理（可提前单独做）**：删除 `src/dashboard/auth.py`、`config/auth/users.json`、`_macros.html` 的 `permission_gated`、`server.py` 的 `permissions` 传参、各 API 的 `require_permission` 依赖，以及 i18n 的 `lock.*` 与相关测试；若需公网访问，同时加 `DASHBOARD_TOKEN` 最小口令门。

---

## 8. 已定决策

| 决策 | 内容 | 状态 / 影响 |
|---|---|---|
| 访问模型 | 单操作员，无 user/permission 矩阵；共享口令 `DASHBOARD_TOKEN`（HTTP Basic） | ✅ 已实现 |
| 外壳 | 左侧栏 App Shell（216px，可折叠 56px，移动端抽屉） | ✅ 已进 mockup |
| 实时 | **SSE 推送 + 断线降级轮询** | 新增 `GET /api/stream` |
| 主题 | **先只做暗色**；令牌按角色分层，为浅色预留 | ✅ 角色层已加 |
| 术语 | **UI 文案改 `Decision` / `Review`**；数据字段与接口名保持 `session` / `audit` | 只改文案 |
| 列表端点 | **新增 `GET /api/sessions`**（扫描目录、分页、筛选） | 后端新增 |
| 移动端 | **完整可用（含写操作）**；破坏性操作二次确认；表格转卡片 | 响应式规范 |
| 原始 JSON | 详情页**默认折叠** | 组件行为 |
| 命名拆分 | `/development` 拆为 **Tools**（只读）+ **Run**（写操作），导航 6 项 | 页面拆分 |

**剩余未定**：暂无。实现阶段若出现新问题再补。

---

## 9. 附：mockup 说明

`docs/mockups/` 下为**静态 HTML**（不依赖服务端、双击可开）：

| 文件 | 内容 |
|---|---|
| `redesign.css` | 新设计系统（令牌 + 组件） |
| `overview.html` | 指挥中心（侧栏外壳 + 健康 + Gate board + 最近决策） |
| `live.html` | 深度监控（Gate 详情 + 控制 + pulse 历史 + 事件） |
| `decision.html` | 决策详情（Pipeline trace + 决策参数 + 图表占位） |

> 这些 mockup 只表达**信息层级与视觉方向**，不代表最终实现；讨论定稿后再落到代码。

---

## 10. 讨论记录

7 个开放问题已全部拍板（见 §8）。仍欢迎补充：

- [x] 导航 6 项：Overview · Live · Decisions · Performance · Tools · Run
- [x] Gate board（判定 + 原因 + Why?）
- [x] Pipeline trace
- [x] 术语：Decision / Review（仅 UI 文案）
- [x] 实时：SSE + 轮询兜底
- [x] 外壳：左侧栏 App Shell
- [x] 认证：共享口令 `DASHBOARD_TOKEN`
- [ ] 还有哪些你每天要看、但这份设计没覆盖的东西？

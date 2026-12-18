# Step 1 — Market Raw Data v1（冻结契约）

> 状态：**Data v1 冻结**（2026-12-18）。策略无关；只读契约 + QA 快照 + 切换流程。主根 `backtest/` 未改写；manifest：`docs/notes/data-v1-manifest.json`。
> 本次优化目标：① 有价值 API 数据保留、API 限制留 comment 且当缺失处理；② macro/micro 固定 2 个，但周期切换优雅；③ symbol 切换优雅；④ 存储合理、为 Step 2 准备。

## 1. 范围与来源

| 类别 | 字段 | 来源 | 限制/处理 |
|---|---|---|---|
| Klines 15m/1h | OHLCV、`close_time`、`quote_volume`、`trades`、`taker_buy_base/quote` | Binance USDⓈ-M `/fapi/v1/klines` | 1000/req；client 分页；只存已收盘 bar；first-write-wins |
| OI 1h | `ts`, `open_interest` | `openInterestHist` | REST 仅 ~30d（29.4d 上限）；更早走 Vision 归档 |
| 全市场账户 LS 1h | `ts`, `long_short_ratio` | `longShortAccountRatio` | 同上 ~30d |
| Taker 买卖量比 1h（新增） | `ts`, `long_short_ratio`（=buySellRatio） | `takerLongShortRatio` | 同上 ~30d；best-effort 增值项，legacy 窗口/hash 不使用 |
| 大户账户 LS 1h（新增） | `ts`, `long_short_ratio` | `topLongShortAccountRatio` | 同上 ~30d；同增值项 |
| Funding | `ts`, `funding_rate` | `/fapi/v1/fundingRate` | 单次 ≤1000；节奏随 symbol（BTC 8h / XAUT 4h） |
| Liquidations | — | Binance 无公开全市场接口 | `derive.liquidations: false`；feature `available=false`；**当没有** |
| Orderbook / aggTrades 历史 / 1d 原生 | — | 不采集 | v1 明确不含（1d/prior-day 可从 klines 派生） |

- API 限制已写入 `config/system.yaml data.derive`、`src/store/history.py`、`src/infrastructure/binance/client.py`；缺失项不阻塞任何 key/架构。
- **Step1 扩展（跨品种）**：`system.yaml data.cross_assets: [BTCUSDT, XAUTUSDT]` 声明同一 root 内对齐的多品种 raw（跨品种相关/比值/相对强弱/lead-lag 输入）；不改 raw 文件格式/旧 key；`config_validate` 校验注册；observation 把 peer klines hash 纳入 key。
- **当前 `backtest/` 覆盖**（manifest 记录精确值）：klines 2026-11-01T23:00Z → 2026-12-15T07:00/08:00/08:30Z（43.4d）；OI/LS 706 条 2026-11-15T23:00Z → 12-15T08:00Z（29.4d）；funding BTC 131 / XAUT 177；无 liquidations；taker/top LS 为新增项，旧根未采（新根下次 derived 抓取自动带上，只 note 不报错）。
- 决策窗口从 2026-11-16T00:00Z 起（derived 起点）；raw 多出的 ~14d 是 warmup。

## 2. 存储布局（Step 2 就绪）

```
<data_root>/<SYMBOL>/manifest.json                 # profile/scheme/timeframes/grid 绑定（防混根）
<data_root>/<SYMBOL>/history/<interval>.jsonl      # klines，按 open_time 升序、append-only、first-write-wins
<data_root>/<SYMBOL>/history/derived/<kind>.jsonl  # OI/LS/takerLS/topLS/funding；按 ts 升序、去重
<data_root>/<SYMBOL>/{feature,read,decision,audit,patch,advice}/  # Step 2+ 产物
```
- JSONL 理由：append-only/流式追加、可读、可增量合并、无 schema 迁移成本；当前规模（每 symbol ~2.6MB/43d）读窗口足够快；单文件按 interval/kind 拆分便于独立缺失检测与回补。
- 数据根按 profile 隔离（`backtest/` legacy；`backtest_<id>` 新周期；research → `shadow_root`）；key 隔离由 `key_era` 保证。
- 只收已收盘 bar；macro 窗口只含决策时刻已收盘的 macro bar；derived 缺失/窗口不足 → `window_at` 返回 None。
- 新 derived 增值项**不进入 legacy `window_hashes`/feature**（避免改旧 key）；Step 2 可按需消费。

## 3. QA / 冻结清单

- `python3 scripts/freeze_raw_data.py --root backtest --out docs/notes/data-v1-manifest.json`（或 `python3 -m src.pipeline.data_qa ...`）：
  - 校验：manifest 匹配、排序、重复、缺口、OHLC 合法、必需字段/扩展字段、derived 必需项存在/非空/排序/去重/字段、坏行；`ok=false` 非零退出；
  - 输出：`dataset_version=raw_v1`、时间、`root`（相对）、profile/hash、source/api_limits、每文件 rows/first/last/gaps/dups/bad/`sha256`/bytes；只读，不写数据根。
- 当前 manifest：`ok=true`（BTC/XAUT；见 `data-v1-manifest.json`）；含 `cross_assets` 对齐清单（声明/存在/缺失）。
- `profile status` 复用同一 QA 摘要（`--no-hash`）显示当前 profile/root/manifest/覆盖/写回能力。
- 冻结含义：`backtest/` raw 不再写；新数据/新周期进新根；raw 本体不入 git（`.gitignore`），manifest 的 sha256 作为完整性锚点；如需离线归档可 `tar -czf` 打包到仓库外并记录 hash（未做，见 residual）。

## 4. 周期切换（优雅）与 symbol 切换

- `profile status`：profile 来源（env/config）、数据根、manifest/覆盖、read mode、writeback、research/shadow。
- `profile use <id> --print-env`：打印 `export TIMEFRAME_PROFILE=...; DATA_ROOT=...`，不改配置；适合并行/脚本。
- `profile use <id>`：改 system.yaml；若 shell 已设 `TIMEFRAME_PROFILE` 会警告“env 覆盖”；research profile 警告；打印当前 shell export。
- `profile init/validate/show/list`：新周期脚手架/校验/展示（含 research/writeback/shadow_root）。
- `TIMEFRAME_PROFILE` + `DATA_ROOT` 是通用切换入口（所有 stage/CLI 生效）；`history` 额外支持 `--profile/--data-root` 单命令；未给根时按约定根（legacy→`backtest`；新→`backtest_<id>`；research→`shadow_root`）。
- `history` 支持多 symbol：`python3 -m src.stages.history BTC XAUT [--profile ...] [--data-root ...]`；symbol 经 `instruments.yaml` 注册表校验（`BTC`/`BTCUSDT` 均可，未知即报错并列出可选项）；path 大写规范化。
- 切换安全检查：`manifest.json` 绑定 profile/scheme，混根 `ManifestMismatch`；`15m_1h` 专属 apply/evolution 写回（`writeback` 标记；其它 profile 拒绝）。
- research 标记：v2 profile `research: true` + `shadow_root=/tmp/...`；`profile use/status` 明确提示非生产。

## 5. 已知限制 / residual（到 10/10 的可选项）

- raw 本体未自动归档到仓库外持久位置（仅 manifest sha256；`/tmp` shadow 仍 ephemeral）。
- 旧 `backtest/` 缺新增 taker/top LS 两项（API 30d 不可回补；Vision 归档仅覆盖 metrics 的 OI/LS + funding + klines；新根才会带上）。
- `--profile/--data-root` 单命令目前只在 `history`；其它 stage 走 env/config（`profile use --print-env` + `status` 已覆盖切换路径）。
- 前向采集器/定时归档未建（冻结期不做）；`history --days` 默认 30 与 profile warmup 未自动联动（长历史用 archive）。
- 当前自评：**9.5/10**（v1 契约/切换/存储/QA 达标；所有 stage 已支持 `--timeframe/--data-root`，env 改为 `TIMEFRAME_PROFILE`/`DATA_ROOT`（旧名兼容）；0.5 分是归档包与旧数据重拉，按用户决定延后到 finalize 后执行——见 `post-finalize-todo.md`）。

## 6. 命名与环境变量（2026-12-18 变更）

- env：`TIMEFRAME_PROFILE`（旧 `BINARY_STAR_PROFILE` 兼容 fallback）、`DATA_ROOT`（旧 `BINARY_STAR_DATA_ROOT` 兼容 fallback）；新名优先。
- CLI：所有 stage 统一 `--timeframe`（别名 `--profile`）+ `--data-root`；profile 相关脚本支持 `--timeframe`（别名 `--profile`）。
- 新数据根规划：`data/`（不再用 `backtest/`）；旧根 finalize 后删除并重拉，见 `post-finalize-todo.md`。

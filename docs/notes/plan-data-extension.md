# 数据扩展计划估算（只读、0 LLM）

> 生成：2026-12-16T05:10:01+00:00 · data_root=`backtest` · 脚本：`scripts/data_extension_plan.py`。
> 目的：把「补 60–90 天数据」拆成新 ts/新 read/LLM 预算/耗时/派生数据阻塞点，供用户决策；**本轮未补数据、未重读**。
> **2026-12-16 追加：方案 C 已验证可行**（Binance Vision 归档 OI/LS/funding/klines 可回填 60–90d，旧 read 可复用）→ 见 [plan-data-archive-feasibility.md](plan-data-archive-feasibility.md) 与 `scripts/backfill_archive.py`；不再需要等 1 个月或改 distill 口径。

## 1. 当前覆盖

| symbol | 决策天数 | ts/天 | 当前 decisions | reads | read 平均耗时 | read 累计耗时 | OI/LS 覆盖 | funding 覆盖 |
|---|---:|---:|---:|---:|---:|---:|---|---|
| BTCUSDT | 29.4 | 48.0 | 1409 | 1416 | 8.0s | 3.1h | 706 条（2026-11-15T23:00:00+00:00 .. 2026-12-15T08:00:00+00:00）| 131 条（2026-11-02T00:00:00.005000+00:00 ..）|
| XAUTUSDT | 29.4 | 48.0 | 1409 | 1418 | 8.0s | 3.1h | 706 条（2026-11-15T23:00:00+00:00 .. 2026-12-15T08:00:00+00:00）| 177 条（2026-11-16T00:00:00+00:00 ..）|

- 当前每 symbol 约 **48 ts/天**（30m 网格）；29.3 天 = 1409 ts。
- **关键阻塞**：`open_interest` / `long_short_ratio` 只有约 30 天历史（Binance API 限制），当前从 11-15 23:00 起；再往前的 ts 因 `window_at` 到「有历史但 ts 前无数据」→ 窗口不完整（skipped_window）。`liquidations` 当前无数据（空）。
- 现有 read 平均 ~8s/次、累计 ~3.1h/symbol（串行 ~3h；实际 wall 更长/可并行）；经验成本 ~$0.0019/次（$0.0015–0.0025 区间粗估，非报价）。

## 2. 目标天数：需要多少新 ts / 新 read / 时间 / 成本

| 目标天数 | 每 symbol 总 ts | 每 symbol 新增 ts | 两 symbol 新增 read | 新增 read 成本（$0.0019/次；区间） | 串行耗时估算（8s/次） |
|---:|---:|---:|---:|---|---|
| 60 | ~2880 | ~1470 | ~2940 | ~$5.6（$4.4–7.4）| ~6.5h |
| 90 | ~4320 | ~2910 | ~5820 | ~$11.1（$8.7–14.6）| ~12.9h |

> 以上是「新增 ts 全要 LLM 读」的上限估算；若用 rule-read / 前向只补部分 / 找到历史 OI/LS 可分别降低。

## 3. 样本充足度（按当前 accepted 速率线性外推；粗略）

| symbol | 当前 accepted closed / test | 到 60 天预计 accepted closed / test | 到 90 天预计 | 门槛（总≥15, test≥5） |
|---|---:|---|---|---|
| BTCUSDT | 59 / 20 | 121 / 41 | 181 / 61 | 当前 ✅ |
| XAUTUSDT | 13 / 2 | 27 / 4 | 40 / 6 | 当前 ❌ |

- 当前 BTC accepted 59 closed / test 20（过 fills 门槛），XAUT 13 / 2（不足）；但**过门禁还需成本后正期望 + ≥2/3 折正 + 每折 test 正**；线性外推只表示样本量会够，不代表会变正。
- 订单/read.macro 分布（当前）：BTCUSDT {'TREND_DOWN': 206, 'TREND_UP': 13, 'RANGE': 3}；XAUTUSDT {'TREND_DOWN': 27, 'TREND_UP': 12, 'RANGE': 1} → 主要是 TREND_DOWN 单边；**更多天数的最大价值是 regime 多样性 + 独立 OOS**，不只是 fills。

## 4. 数据扩展方案对比（阻塞点：OI/LS 只有 30 天）

| 方案 | 做法 | 旧 29.3 天 read | 新数据 read | 成本/耗时 | 风险/改动 |
|---|---|---|---|---|---|
| **A 前向累积（推荐先做）** | 等/持续采集新天（保持 OI/LS 完整）；到 60 天约需再 ~31 天；期间可每周跑 0-LLM 自检/rule-read | 复用 | 只读新增 ~2947 次（60d） | ~$5.6（$4.4–7.4）/ ~6.5h 串行 | 无口径/代码改动；但等 1 个月，新 ts 才完整 |
| **B 回填 60d + 放宽旧 ts 派生** | 回填 60d raw；对 OI/LS 起点前的旧 ts 允许缺失（改窗口/特征口径，**bump distill_version**）| 旧 read 失效（distill_version 变）→ 全部重读 ~5760 次 | 全部 60d | ~$10.9（$8.6–14.4）/ ~12.8h 串行 | 快；但**旧一半缺 OI/LS**（测量口径变了；read 质量/策略可能受影响），需设计+测试+重读 |
| **C 找历史 OI/LS 源** | 若能用 Binance 归档/第三方补齐 60d OI/LS（需核对小时粒度/字段）| 复用（现有 29d 的 last-2/last-1 不变）| 新增 ~2947 次 | ~$5.6 / ~6.5h + 数据工程 | 最干净；但历史 OI/LS 可得性/粒度未验证（需另查；可能无小时级） |
| **D rule-read（0 LLM）** | 用 features 规则 read 代替 LLM read（P0-3；rule r2.0_loose2 最接近门禁，仅 fills 13<15）| 0 LLM（但需新 read 表示/版本；决策需重算）| 0 LLM | **$0**；只需数据+特征+计算；耗时本地 | 需架构改动（read 层合成/新 read_key 或 rule version）+ 旧 OI/LS 缺失处理；且 rule 收益尚不稳健（P0-5） |

## 5. 建议（本轮未执行任何数据/LLM 操作）
1. **不要现在就为「回填 60d + 全量重读」批预算**：OI/LS 30 天限制使旧一半数据缺关键派生；直接回填+放宽会改变测量口径（需 distill_version 变更 + 全读），且近门禁候选在周窗/6 折/bootstrap 下不稳健（P0-5 walkforward）→ 先解决「数据可扩展性」更值。
2. **优先方案 A（前向累积）+ 并行 0-LLM**：从今天起继续采集（OI/LS 完整），约 4 周后自然到 60 天；期间做 rule-read / 策略结构 / 代码变体（0 LLM）与每周 `system_healthcheck.py` / `validate_v2_*` 复核；届时新增 read ~$5.6、~6.5h（只需读新 ts，旧 read 复用）。
3. 若想更快：先验证 **C（历史 OI/LS 可得性）**；若可得，则只需新 30d 读（~$5.6）且旧 read 复用；若不可得，再决定是否接受 B（缺 OI/LS 的旧半段 + distill 版本变更 + 60d 全读 ~$10.9）。
4. **rule-read 是 0-LLM 的替代路径**（P0-3/P0-5 里最接近门禁：rule r2.0_loose2 accepted +1.99/test +0.49/folds [−0.25,+1.75,+0.49]，仅 fills 13<15；但 4 周窗 [−1.33,−2.10,4.77,0.65]、bootstrap P=0.611 → 仍需更多数据/架构设计）。若要评估，先做设计（read 层规则化 + 新版本 key + 旧数据兼容 + 门禁），0 LLM 可试算。
5. 当前已 apply 的 XAUT 配置在新口径 −19.00R；不要实盘；是否回滚等你定。

## 6. 口径/成本说明

- 成本是**经验粗估**（之前 XAUT 1361 / BTC 1269 新 read ≈ $2.54/次 run ≈ $0.0019/read；按 $0.0015–0.0025 区间给范围）；实际以 DeepSeek 账单为准。
- 新增 ts 数按 30m 网格 48/天估；若改 1h 网格（24/天）可减半 ts/read，但需重新设计网格/策略与旧数据兼容（另议）。
- 本脚本只读；未改数据/config/read/decision；未调用 LLM；未启动 server。


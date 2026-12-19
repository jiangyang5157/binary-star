# P0-2 归因分析：读错方向 vs 止损太紧被扫 + 多折/regime/方向 + live 单仓位重叠（只读报告）

> 生成：2026-12-16T04:08:26+00:00 · data_root=`backtest` · 脚本：`scripts/validate_attribution.py`（只读、0 LLM；未写数据/config/audit）。
> 口径：`audit`=旧审计（fee 0.0004/边，未计 SL buffer）；`live`=主口径（taker 0.001/边 + SL buffer 重放；同 P0-1）。
> 说明：forward 用与 audit 相同的 micro bars；MFE/MAE 来自 audit outcome（成交后到出场前）；`would-hit-TP after SL` 看 SL 出场后 8h/24h（32/96 根 15m）是否触及原 TP；`risk/ATR`：vp_trend 用 micro ATR、vp_range 用 macro ATR。

## BTCUSDT（decisions=1409 · orders=222 · SL buffer=10.0）

- 总体：closed **126**（TP 24 / SL 102）· no_fill 96 · 胜率 audit 31.7% / live 23.0% · audit **-12.88R** / live **-48.95R** · avg -0.102 / -0.388

### 1) 多折 / 70-30（按 decisions 时间序；audit → live）

| 段 | closed | TP/SL | 胜率(audit) | audit R | live R | avg audit / live |
|---|---:|---:|---:|---:|---:|---|
| 70% train | 86 | 13/73 | 24.4% | -17.25 | -45.76 | -0.201 / -0.532 |
| 30% test | 40 | 11/29 | 47.5% | +4.37 | -3.19 | +0.109 / -0.080 |
| F1 | 42 | 6/36 | 19.0% | -13.76 | -23.69 | -0.328 / -0.564 |
| F2 | 43 | 7/36 | 30.2% | -3.27 | -21.67 | -0.076 / -0.504 |
| F3 | 41 | 11/30 | 46.3% | +4.15 | -3.58 | +0.101 / -0.087 |

### 2) 亏损归因：SL 分类（audit 口径；括号为 live 口径 R）

| SL 类型 | n | audit R | live R | avg audit | 平均/中位 MFE? | 说明 |
|---|---:|---:|---:|---:|---|---|
| initial_dir_wrong | 15 | -17.18 | -20.91 | -1.145 | — | 初始 SL 被扫，MFE<0.25R → 几乎没给有利机会（方向/入场/时机错为主） |
| initial_small_profit | 12 | -13.80 | -16.88 | -1.150 | — | 初始 SL 被扫，0.25≤MFE<0.75R → 小幅浮盈后回落 |
| moved_loss_reduced | 48 | -20.89 | -31.12 | -0.435 | — | SL 已移动（breakeven/trailing）后亏着出 → 保护性止损被扫 |
| moved_profit_locked | 27 | +8.95 | -0.77 | +0.331 | — | SL 已移动后仍盈利出 → trailing 锁利（算赢） |

- SL 总数 102：**初始 SL 27**（MFE<0.25R: 15；0.25–0.75R: 12；≥0.75R: 0；≥0.5R: 0；≥1R: 0）· moved 75 · gap 0；MFE 中位/均值 = +0.72 / +0.83 R
- SL 后 8h 内触及**原 TP**：初始 SL 6/27（22.2%）· moved 47/75（62.7%）· 全部 53/102（52.0%）；SL 后同窗口 MFE≥1R：初始 15/27、moved 62/75
- SL 后 24h 内触及**原 TP**：初始 SL 11/27（40.7%）· moved 57/75（76.0%）· 全部 68/102（66.7%）；SL 后同窗口 MFE≥1R：初始 18/27、moved 66/75
- risk/ATR（vp_trend=micro / vp_range=macro）：n=126，中位 = +1.25 ATR；<1 ATR 3（2.4%）、<0.5 ATR 0、≥1 ATR 123

### 3) 方向 / read 准确率（forward 从决策参考价起算；1h/2h/4h/8h = 4/8/16/32 根 15m）

| 指标 | 1h | 2h | 4h | 8h |
|---|---:|---:|---:|---:|
| chosen 方向正确率（orders） | 115/222（51.8%） | 108/222（48.6%） | 117/222（52.7%） | 117/222（52.7%） |
| read.macro 方向正确率（全部 decisions） | 371/734（50.5%） | 375/732（51.2%） | 373/728（51.2%） | 366/720（50.8%） |
| read.macro 方向正确率（orders） | 115/219（52.5%） | 108/219（49.3%） | 115/219（52.5%） | 115/219（52.5%） |

### 4) 按 read.macro / feature regime / 策略 / 方向（audit → live）

| 分组 | orders | closed | TP/SL | 胜率(audit) | audit R | live R |
|---|---:|---:|---:|---:|---:|---:|
| read.macro=RANGE | 3 | 3 | 0/3 | 33.3% | -0.48 | -1.06 |
| read.macro=TREND_DOWN | 206 | 116 | 23/93 | 31.9% | -10.86 | -44.68 |
| read.macro=TREND_UP | 13 | 7 | 1/6 | 28.6% | -1.54 | -3.20 |
| regime=chaos | 6 | 2 | 1/1 | 50.0% | +0.06 | -0.09 |
| regime=expanding | 12 | 6 | 0/6 | 16.7% | -0.51 | -1.30 |
| regime=other | 16 | 13 | 2/11 | 15.4% | -5.42 | -8.53 |
| regime=squeeze | 19 | 12 | 1/11 | 16.7% | -6.63 | -9.06 |
| regime=trend | 115 | 65 | 13/52 | 33.8% | -1.54 | -24.39 |
| regime=trend_strong | 54 | 28 | 7/21 | 42.9% | +1.17 | -5.57 |
| strategy=vp_range | 3 | 3 | 0/3 | 33.3% | -0.48 | -1.06 |
| strategy=vp_trend | 219 | 123 | 24/99 | 31.7% | -12.40 | -47.88 |
| direction=LONG | 16 | 10 | 1/9 | 30.0% | -2.02 | -4.26 |
| direction=SHORT | 206 | 116 | 23/93 | 31.9% | -10.86 | -44.68 |

### 5) 执行口径：live 单仓位 vs 回测全订单（近似）

- live `loop.py` 是单仓位状态机（IDLE→PENDING→OPEN→IDLE）：有 pending/open 时**不再处理新决策**；而回测/audit 对每个 ts 的订单独立审计 → 同时段重叠订单在 live 会被忽略。
- 若按「上一笔 pending/open 期间忽略新决策」近似：**accepted 108 / 共 222**（跳过 114 单，跳过单 audit R -6.87 / live R -26.76）
  - 全订单（回测口径）：closed 126（TP 24 / SL 102）· 胜率 31.7% · audit **-12.88R** / live **-48.95R** · avg -0.102 / -0.388
  - 单仓位近似（live 口径）：closed 59（TP 10 / SL 49）· 胜率 32.2% · audit **-6.01R** / live **-22.18R** · avg -0.102 / -0.376
  - 近似限制：跳过后 accepted 的成交/结局仍用原独立审计结果（未重新按 live 时序重算）；pending 超时按 2h；live 每 tick 价格/滑点差异未计。

### 6) 该 symbol 的归因结论（自动阈值口径）
- 初始 SL 中 **MFE<0.25R 占 55.6%（15/27）**、MFE≥0.5R 占 0.0%、≥0.75R 占 0.0%；moved 止损 75 单（占 SL 73.5%）。
- 全部 SL 中，SL 后 24h 内触及原 TP 的占 66.7%（68/102）；SL 后 24h MFE≥1R 占 82.4%。

## XAUTUSDT（decisions=1409 · orders=40 · SL buffer=1.0）

- 总体：closed **23**（TP 3 / SL 20）· no_fill 17 · 胜率 audit 26.1% / live 17.4% · audit **-5.94R** / live **-19.00R** · avg -0.258 / -0.826

### 1) 多折 / 70-30（按 decisions 时间序；audit → live）

| 段 | closed | TP/SL | 胜率(audit) | audit R | live R | avg audit / live |
|---|---:|---:|---:|---:|---:|---|
| 70% train | 20 | 3/17 | 30.0% | -2.31 | -14.18 | -0.115 / -0.709 |
| 30% test | 3 | 0/3 | 0.0% | -3.64 | -4.81 | -1.213 / -1.604 |
| F1 | 8 | 2/6 | 37.5% | +1.26 | -1.91 | +0.157 / -0.239 |
| F2 | 11 | 1/10 | 18.2% | -3.92 | -10.60 | -0.356 / -0.963 |
| F3 | 4 | 0/4 | 25.0% | -3.29 | -6.49 | -0.821 / -1.622 |

### 2) 亏损归因：SL 分类（audit 口径；括号为 live 口径 R）

| SL 类型 | n | audit R | live R | avg audit | 平均/中位 MFE? | 说明 |
|---|---:|---:|---:|---:|---|---|
| initial_dir_wrong | 4 | -4.91 | -6.58 | -1.227 | — | 初始 SL 被扫，MFE<0.25R → 几乎没给有利机会（方向/入场/时机错为主） |
| initial_small_profit | 5 | -6.35 | -8.85 | -1.271 | — | 初始 SL 被扫，0.25≤MFE<0.75R → 小幅浮盈后回落 |
| initial_gave_back | 1 | -1.20 | -1.56 | -1.196 | — | 初始 SL 被扫，MFE≥0.75R → 曾明显浮盈后回落（目标/止损/追踪偏紧） |
| moved_loss_reduced | 3 | -1.16 | -2.29 | -0.387 | — | SL 已移动（breakeven/trailing）后亏着出 → 保护性止损被扫 |
| moved_profit_locked | 7 | +3.10 | -1.19 | +0.442 | — | SL 已移动后仍盈利出 → trailing 锁利（算赢） |

- SL 总数 20：**初始 SL 10**（MFE<0.25R: 4；0.25–0.75R: 5；≥0.75R: 1；≥0.5R: 2；≥1R: 0）· moved 10 · gap 0；MFE 中位/均值 = +1.08 / +1.10 R
- SL 后 8h 内触及**原 TP**：初始 SL 1/10（10.0%）· moved 2/10（20.0%）· 全部 3/20（15.0%）；SL 后同窗口 MFE≥1R：初始 4/10、moved 5/10
- SL 后 24h 内触及**原 TP**：初始 SL 1/10（10.0%）· moved 7/10（70.0%）· 全部 8/20（40.0%）；SL 后同窗口 MFE≥1R：初始 4/10、moved 9/10
- risk/ATR（vp_trend=micro / vp_range=macro）：n=23，中位 = +2.00 ATR；<1 ATR 1（4.3%）、<0.5 ATR 0、≥1 ATR 22

### 3) 方向 / read 准确率（forward 从决策参考价起算；1h/2h/4h/8h = 4/8/16/32 根 15m）

| 指标 | 1h | 2h | 4h | 8h |
|---|---:|---:|---:|---:|
| chosen 方向正确率（orders） | 18/40（45.0%） | 15/40（37.5%） | 19/40（47.5%） | 14/40（35.0%） |
| read.macro 方向正确率（全部 decisions） | 320/625（51.2%） | 309/625（49.4%） | 319/625（51.0%） | 302/621（48.6%） |
| read.macro 方向正确率（orders） | 18/39（46.2%） | 15/39（38.5%） | 18/39（46.2%） | 13/39（33.3%） |

### 4) 按 read.macro / feature regime / 策略 / 方向（audit → live）

| 分组 | orders | closed | TP/SL | 胜率(audit) | audit R | live R |
|---|---:|---:|---:|---:|---:|---:|
| read.macro=RANGE | 1 | 1 | 0/1 | 100.0% | +1.40 | +1.02 |
| read.macro=TREND_DOWN | 27 | 15 | 2/13 | 20.0% | -7.29 | -13.31 |
| read.macro=TREND_UP | 12 | 7 | 1/6 | 28.6% | -0.05 | -6.70 |
| regime=chaos | 1 | 0 | 0/0 | 0.0% | 0.00 | 0.00 |
| regime=expanding | 1 | 1 | 0/1 | 100.0% | +1.40 | +1.02 |
| regime=other | 7 | 1 | 0/1 | 0.0% | 0.00 | -0.13 |
| regime=squeeze | 4 | 2 | 2/0 | 100.0% | +2.32 | +1.65 |
| regime=trend | 19 | 14 | 1/13 | 21.4% | -3.55 | -13.39 |
| regime=trend_strong | 8 | 5 | 0/5 | 0.0% | -6.10 | -8.14 |
| strategy=vp_range | 1 | 1 | 0/1 | 100.0% | +1.40 | +1.02 |
| strategy=vp_trend | 39 | 22 | 3/19 | 22.7% | -7.34 | -20.01 |
| direction=LONG | 12 | 7 | 1/6 | 28.6% | -0.05 | -6.70 |
| direction=SHORT | 28 | 16 | 2/14 | 25.0% | -5.89 | -12.30 |

### 5) 执行口径：live 单仓位 vs 回测全订单（近似）

- live `loop.py` 是单仓位状态机（IDLE→PENDING→OPEN→IDLE）：有 pending/open 时**不再处理新决策**；而回测/audit 对每个 ts 的订单独立审计 → 同时段重叠订单在 live 会被忽略。
- 若按「上一笔 pending/open 期间忽略新决策」近似：**accepted 20 / 共 40**（跳过 20 单，跳过单 audit R -4.12 / live R -9.63）
  - 全订单（回测口径）：closed 23（TP 3 / SL 20）· 胜率 26.1% · audit **-5.94R** / live **-19.00R** · avg -0.258 / -0.826
  - 单仓位近似（live 口径）：closed 12（TP 2 / SL 10）· 胜率 33.3% · audit **-1.82R** / live **-9.36R** · avg -0.152 / -0.780
  - 近似限制：跳过后 accepted 的成交/结局仍用原独立审计结果（未重新按 live 时序重算）；pending 超时按 2h；live 每 tick 价格/滑点差异未计。

### 6) 该 symbol 的归因结论（自动阈值口径）
- 初始 SL 中 **MFE<0.25R 占 40.0%（4/10）**、MFE≥0.5R 占 20.0%、≥0.75R 占 10.0%；moved 止损 10 单（占 SL 50.0%）。
- 全部 SL 中，SL 后 24h 内触及原 TP 的占 40.0%（8/20）；SL 后 24h MFE≥1R 占 65.0%。

## 结论与对进化方案的含义（人工解读；脚本只读）
- 读 `§2/§6`：若初始 SL 中 MFE<0.25R 占主导 → 主要是方向/入场/时机错（读错方向或追单）→ 应改策略/read/过滤器；若 MFE≥0.5R 或 SL 后回 TP 占比高 → 主要是止损/追踪/目标设置太紧（被扫）→ 应调 exit/结构缓冲/目标；若 moved 止损占比高 → breakeven/trailing 触发过早。
- 读 `§1/§4`：3 折/70-30 与 regime 分组看稳定性；若正收益只集中在某一折/某 regime → 过拟合/样本不足。
- 读 `§5`：若重叠订单很多且单仓位近似结果明显不同 → 回测/进化当前高估了可交易机会；进化评估/回测需要模拟 live 的单仓位状态机（或至少过滤重叠订单），这是比继续调参更优先的口径问题。
- 本报告未改任何数据/config/audit；下一步 P0-3（特征/规则基线）与 P0-4 口径定稿/进化方案调整需用户确认。


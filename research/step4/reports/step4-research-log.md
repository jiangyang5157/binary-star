# Step4 策略研究 log（2026-12-19；Step1/2/3 冻结；0 LLM）

> 计划：`step4-research-plan.md`；runner：`scripts/step4_research.py`；数据：`data/`（180d, BTC+XAUT, 15m_1h, 17,434 obs）；read_mode=none。
> 预注册 split：**dev** ts<1792108800000（2026-10-16 00:00 UTC，~118d）；**val** ts≥1792108800000（~64d）。两 symbol 都报告。
> 固定 SL/TP（**无 trailing/partial**；移动止损留作未来）；费用=2×taker（0.001/边）；sl buffer 按 symbol；SL-first；单 symbol 一次 1 个 pending/open。
> 诚实声明：本轮报告同时列 dev/val 作 monitoring，**val 不是严格盲测**；选择以 dev + 两 symbol 一致性为主；任何结论都是 exploratory，不是 OOS 认证。

## Run 0 — vp_regime baseline（新根）

文件：`step4-research-vp-regime-baseline.md/.json`；variant `vp_regime_base`；strategy_hash `4600a8da95b7`。
核心（full）：

| symbol | closed | win | net R | gross R | fee R | avgWin / avgLoss | maxDD | TP/SL |
|---|---:|---:|---:|---:|---:|---|---:|---|
| BTCUSDT | 141 | 28.4% | -100.808 | -14.584 | 86.224 | 1.57 / -1.62 | -102.2 | 40/101 |
| XAUTUSDT | 109 | 17.4% | -131.259 | -28.589 | 102.670 | 2.42 / -1.97 | -131.3 | 19/90 |

- 旧根 baseline（40 closed / net −31.7R）在新根上复现为更大规模负值；**gross 与 net 都负**；fee 是主要拖累（BTC 0.61R/trade、XAUT 0.94R/trade）。
- range branch：BTC 6 closed / 0% win / net −11.6R；XAUT 8 closed / 0% win / net −20.4R → 明确拖累。
- trend branch：BTC 135 closed / 29.6% / net −89.2R；XAUT 101 / 18.8% / −110.9R。
- hold 主因：risk_gate（2900/2854）、rr_net_failed（2426/2457）、no_trigger、regime_ambiguous 1282/1186、entry_distance；说明成本/RR 门与触发都严；但先看结构。

## Round 1 — 预注册结构假设（5 变体）

文件：`step4-research-vp-regime-round1.md/.json`；run elapsed 17.7s；0 LLM。

| variant (full net R) | BTC closed/net | BTC gross | XAUT closed/net | XAUT gross | 结论 |
|---|---:|---:|---:|---:|---|
| baseline | 141 / −100.81 | −14.58 | 109 / −131.26 | −28.59 | baseline |
| `vp_range_off` (H1) | 135 / −89.18 | −8.58 | 101 / −110.86 | −20.59 | range off 略好，但仍大负 |
| `vp_trend_wide_stop` (H2, 1.5 ATR) | 39 / **−19.10** | **+1.11** | 68 / −56.68 | −12.20 | **最大改善**；fee 降；BTC gross 转正；XAUT 仍负 |
| `vp_trend_adx22` (H3) | 113 / −64.04 | −0.69 | 80 / −77.62 | −9.60 | 减少弱趋势；改善但不及宽止损 |
| `vp_trend_no_bos` (H4) | 116 / −65.26 | +2.91 | 86 / −97.36 | −18.16 | BTC 改善，XAUT 改善有限 |
| `vp_trend_patterns_only` (H5) | 112 / −66.84 | −0.15 | 80 / −88.40 | −14.51 | 与 no_bos 类似 |

- 结论：**range branch 去掉；宽止损（cost geometry）是第一优先**（fee_R 仍 ~0.5R/trade）；XAUT 在所有变体都仍负，尚未找到它的可行结构；触发/ADX 过滤有改善但不足以转正。
- 未做：移动止损；未改 schema；未用 read；未做目标/入场偏移测试。

## Round 2 — 预注册组合（4 变体；基于 Round1，非网格）

- `vp_trend_wide1p5_adx22`：宽止损 1.5 + ADX≥22
- `vp_trend_wide1p5_no_bos`：宽止损 1.5 + 无 BOS（CHoCH/pattern）
- `vp_trend_wide1p5_adx22_no_bos`：三者组合
- `vp_trend_wide2p0`：宽止损 2.0（进一步 fee_R）
文件：`step4-research-vp-regime-round2.md`（待跑）。

## Round 2 结果（预注册 4 个组合；0 LLM；16.4s）

文件：`step4-research-vp-regime-round2.md/.json`。

| variant (full) | BTC closed/net | BTC gross | BTC dev/val net | XAUT closed/net | XAUT gross | XAUT dev/val net |
|---|---:|---:|---|---:|---:|---|
| `vp_trend_wide1p5_adx22` | 25 / **−5.26** | **+6.20** | −2.83 / −2.43 | 54 / −34.76 | −1.40 | −16.65 / −18.11 |
| `vp_trend_wide1p5_no_bos` | 31 / −12.03 | +3.30 | −8.22 / −3.81 | 56 / −51.40 | −12.66 | −32.18 / −19.22 |
| `vp_trend_wide1p5_adx22_no_bos` | 22 / −5.98 | +3.62 | −2.27 / −3.71 | 42 / −29.72 | −1.86 | −20.18 / −9.54 |
| `vp_trend_wide2p0` | 13 / −11.52 | −4.22 | −9.03 / −2.49 | 54 / −34.86 | −5.97 | −15.48 / −19.38 |

**vp_regime 结论（停止该策略方向）**：
- 最好的是 `vp_trend_wide1p5_adx22`（range off + stop 1.5 ATR + macro ADX≥22）：BTC 25 closed / 44% win / gross +6.2R / **net −5.26R**（fee 11.45R）；XAUT 54 closed / 25.9% / gross −1.40 / net −34.76R。**没有 net 为正的版本**；BTC 只是接近盈亏平衡（n=25 很小，val net −2.43），XAUT 仍显著为负。`wide1p5_adx22_no_bos` 类似。
- 停止理由：两轮预注册结构变体（baseline + round1 5 + round2 4）已覆盖 range/branch、止损几何、ADX 过滤、触发类型；**没有在 dev+val 两 symbol 上出现 net 正、交易数足够的结果**；继续在 BTC 上微调将过拟合（n=25）。
- 记录 best-on-dev 候选：`vp_trend_wide1p5_adx22`（BTC 形态）仅作 “near-breakeven” 记录，不作为生产候选；XAUT 结构不成立。
- 未做：移动止损、trailing/partial、target 变换、market entry（新策略会做）；不改变 Step1/2/3。

## 下一步（Round 3 / 新策略）

- 不开更多 vp_regime 参数；进入新策略（按计划）：
  1. `ema_trend`：只 EMA（21/55/200 或 8/21/55）+ ATR，简单趋势/回踩；固定 SL/TP；0 LLM；market/limit 需明确；
  2. `squeeze_breakout`：volatility/Donchian/squeeze，无 VP；同样固定 SL/TP。
- 0 LLM；研究 runner 需扩展为多策略（strategy registry）与 market entry 模拟；先实现 `ema_trend`，再视结果决定 `squeeze_breakout`。

## 评估口径修订（owner 2026-12-19 反馈）

**胜率只是诊断，不是目标。** 主指标：**net R / avg R（expectancy，fee+slip 后）**、payoff（avgWin/|avgLoss|）、profit factor（PF）、maxDD、max consecutive losses、worst trade R、尾部（≤−1.5R 次数）；TP/SL 数量与 avgWin/avgLoss 必须一起看。  
公式：`E[R] = p*avgWin + (1−p)*avgLoss`。例：30% win、avgWin +2.5R、avgLoss −1.0R → E=+0.05R/trade；40% win、avgWin +1.0R、avgLoss −1.2R → E=−0.32R/trade → **低胜率组更优**。  
目标画像：**允许小输、绝不大输、接受小赢、偶尔大赢**；固定 SL/TP + sl buffer 让单笔尾部可控，但要看 worst R / 连续亏损 / maxDD，而非追求高胜率。  
`scripts/eval_strategy_decision.py::_stats` 已新增 `payoff_ratio/profit_factor/fee_r_per_trade/worst_trade_r/best_trade_r/max_consec_losses/tail_loss_1p5/big_win_2r`；research 报告表已改为 net R/avg R/payoff/PF/worst/连续亏损/maxDD/TP-SL 为主，win rate 标为诊断。

## 新策略 A — `ema_trend`（简单 EMA；已实现；0 LLM）

- 实现：`src/pipeline/strategy_decision/ema_trend.py`；Step4 支持 `strategy: ema_trend`；`builder` 多策略 dispatch；`eval_strategy_decision.py` 新增 **market next-open** 成交（`order_type=market`；next micro bar open；limit 路径保持不变）。
- 基线：`ema_trend_base`：micro 8x21 金叉/死叉（age≤4），macro alignment 同向，price 在 EMA55 同侧；ATR 1.5 stop；2R target；market next-open；fixed SL/TP。
  - BTC：123 closed，win 35.8%，gross +6.28R，fee 52.43R，**net −46.14R**；avgWin 1.52 / avgLoss −1.43。
  - XAUT：43 closed，win 32.6%，gross −2.50R，net −24.99R。
  - 结论：gross 微正但 fee 高；win rate 无意义，net 仍负。
- Round1（5 变体；`ema_trend_round1`）：
  - `ema_atr2p0`: BTC net −44.31 / XAUT −36.23；`ema_21x55`: BTC −45.01 / XAUT −4.79（极低 n）；`ema_no_macro`: BTC −167.66 / XAUT −90.20（过度交易）；**`ema_adx22`**：BTC net −12.44（gross +0.39，32 closed，34.4% win，payoff 1.54）；XAUT net −7.66（gross +2.23，18 closed，38.9% win，payoff 1.32）；`ema_target3r`：BTC win 27.7%、gross +11.44、net −69.08（fee 80.5；payoff 2.38 但交易多）；XAUT −83.49。
- Round2（4 组合；`ema_trend_round2`）：
  - **`ema_adx22_atr2p0`**（最佳）：BTC 36 closed / win 38.9% / gross +5.37 / fee 12.32 / **net −6.95** / payoff 1.20 / PF 0.77 / worst −1.63 / maxDD −12.59；val n=14 / **net +0.24** / PF 1.02；XAUT 25 closed / win 36.0% / gross +1.14 / fee 11.68 / **net −10.54** / PF 0.55；val XAUT −5.73。
  - `ema_adx22_target3r`: BTC win 23.1% / gross −3.72 / net −23.85 / PF 0.49（低胜率高 payoff 1.63 但 gross 不成立）；XAUT −24.43；`ema_adx22_atr2p0_target3r`: BTC −11.84 / XAUT −26.89；`ema_atr2p0_target3r`: BTC −55.87 / XAUT −62.05。
  - 结论：**EMA 也在两轮后停止**；最好 `ema_adx22_atr2p0` 两 symbol gross 均正，但 net 均负（XAUT 明显）；BTC val n=14 net 微正（+0.24，PF 1.02）样本太小；未达到“net 正、两 symbol 成立、样本够”的候选。低胜率 3R 没有自动更优——net/expectancy 才说了算。
- 下一步：`squeeze_breakout`（volatility/Donchian，无 VP；同 split/cost/risk/fixed SL/TP）；然后汇总本轮 best/failed 与报告。0 LLM。

## 订单/入场质量（fillability；owner 2026-12-19 反馈后新增，独立于 P&L）

**原则**：order 出来能入场也是 order 质量；未成交不算亏损，但**没有上桌/验证机会**。报告必须分开看 `enter → busy → active → filled → closed`；不能用少量 closed 的胜率直接下结论，也不能把 timeout 当亏损混入 net R。

新增指标（`scripts/eval_strategy_decision.py` / `scripts/step4_research.py`）：
- `enter` = enter 信号数；`busy` = 因已有 pending/open 被跳过的信号；`active = enter − busy`（真正参与入场判定）；`filled = closed + open_end`；`fill_rate = filled/active`；`timeout`、`timeout_rate = timeout/active`；`signal_fill_rate = filled/enter`（含 busy 稀释）；`avg fill wait bars`（成交等待）；按 branch 也输出。
- 报告新增「订单/入场质量」表 + branch 表含 enter/busy/timeout/filled/fill rate；JSON 保留全部字段。

**新根 vp_regime baseline 的实际数字（full）**：

| symbol | enter | busy | active | filled | fill rate | timeout | signal fill rate | avg wait bars |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BTC | 296 | 85 | 211 | 141 | **66.8%** | 70 | 47.6% | 2.73 |
| XAUT | 220 | 71 | 149 | 110 | **73.8%** | 39 | 50.0% | 2.29 |

- Branch：range BTC enter 10 / busy 3 / timeout 1 / filled 6 / fill 85.7%；XAUT enter 14 / busy 5 / timeout 1 / filled 8 / fill 88.9%；trend BTC enter 286 / fill 66.2%；XAUT 206 / fill 72.9%。
- **range 的“单数少”主要是信号生成少（BTC 10 enter、XAUT 14 enter / 8717 decisions），不是 fill 失败**（其 fill rate 反而高）；strict range regime + edge + rejection + RR/cost gate 使样本饥饿；6/8 closed 的 0% 胜率不能下结论。trend 有 1/3 active 单 timeout（limit 未触价），signal fill ~48–50%；busy skip ~29–32% of enters。
- EMA（market next-open）：active 单 fill **100%**（timeout 0，avg wait 1 bar）；但 busy skip 大（如 baseline BTC enter 236 / busy 113 / active 123 → signal fill 52.1%；best ADX22+ATR2.0 BTC enter 60 / busy 24 / active 36 → signal fill 60%）。所以 market 解决 fill，但仍有信号被 busy 跳过；不能只看 closed。
- **后续策略/订单设计**：评价必须同时看 P&L（net R/expectancy/payoff/PF/tail/DD）与 fillability（filled/closed 数、fill rate、timeout、busy）；低 fill 策略先改 order 方式/entry offset/timeout（对比 market/limit），或在报告中标注“样本不足”。当前不改变已停止策略结论；squeeze 将同表报告。

## Round 3（EMA；owner 扩大授权后，预注册 6 个单因素）— 接近但仍未净正

文件：`step4-research-ema-trend-round3.md/.json`；`ema_adx28_atr2p0` 审计见 `step4-audit-ema-adx28.md`。

- 最接近：**`ema_adx28_atr2p0`**：BTC 12 closed / win 41.7% / gross +2.779 / fee 3.772 / **net −0.993** / PF 0.89 / val n=5 net −0.281；XAUT 13 closed net −7.838 / gross −1.467。**n=12 太小，不能当正收益候选**。
- `ema_adx22_atr2p5`：BTC full net −8.089 但 val +2.186（n13）；XAUT −20.43（val −8.05）；`ema_adx22_atr2p0_age2` BTC net −5.152 / val −1.744；`ema_adx25`/`atr2.0` −8.57；`trend200`/`no_trend` −8.58；均未 net 正。
- `vp`/`ema`/`squeeze` 已有 3 个策略方向；squeeze round2 后**均负**（best 待整理：`sq_bp10` BTC net −35.20；`sq_bp30` BTC −50.32 / XAUT −7.64 gross +2.23；无正）。
- 当前结论：**尚无 net 正、样本足够的候选**；BTC 最接近仅差 ~1R（n=12，val n=5）→ 继续会很容易过拟合。owner 新目标：至少一个 symbol 正收益；需要 audit 工具 + 更谨慎地做 **成本/几何/过滤**，并准备扩数据/Step2 特征（20/80 MA 当前 Observation 没有；taker/top 仅近 29d）。
- **Audit 工具**：`step4_data_audit.py`、`step4_strategy_audit.py`；数据审计：字段全非空、taker/top 仅 1411/8717、donchian breakouts 831；候选逐笔/funnel/完整性检查通过（无未来/重叠/价格不一致）。

## Round 4（EMA；audit 后邻域；仍未净正）与 audit 读数

- `ema_adx28_atr2p0` audit（`step4-audit-ema-adx28.md`）：
  - BTC n=12；long 6 单 **net +0.472R** / short 6 单 −1.465R；trend_up +0.472 / trend_down −1.465；ADX 25–30 +0.915 / 30+ −1.909；vol compressing +3.425（n2）/ expanding −2.361（n4）/ normal −2.057（n6）；hold 5–9 负、20+ 正；全部 integrity/funnel ✅。
  - XAUT n=13 net −7.84；long/short 均弱。样本都太小，**不能按 side/ADX/vol 事后挑最优格**。
- Round4（4 变体；`step4-research-ema-trend-round4.md`）：
  - **`ema_adx28_atr2p5`**：BTC 12 closed / win 41.7% / gross +2.823 / fee 3.034 / **net −0.211** / PF 0.98 / worst −1.50 / maxDD −3.40；val n=5 net −0.029；XAUT 11 closed net −6.442。
    - audit：long 6 单 **net +0.966R**（PF 1.24）/ short 6 单 −1.177R；仍 n=6，不能当正收益策略。
  - `ema_adx30_atr2p0` BTC −3.068 / XAUT −1.955；`ema_adx30_atr2p5` BTC −2.663；`ema_adx28_atr2p5_age2` BTC −0.564 / XAUT −2.492。
- 当前最接近：BTC `ema_adx28_atr2p5` net **−0.211R / 12 笔**（long-only 6 笔 +0.966R）；`ema_adx22_atr2p0` val +0.24R（n14）；**无 net 正、样本足够的候选**。
- **判断**：180d 上 ADX≥28 只剩 12 笔；再调就是过拟合。要在“至少一个 symbol 正收益”上拿到更可信结果，优先 **扩历史（archive 360d，0 LLM）→ Step2 重跑**，用同一套 audit；或在明确标注 exploratory 下测试 long-only/成本几何，但暂不当作正收益策略。
- 0 LLM；移动止损不做；Step1/2 当前 root 未改。

## 360d 扩展与候选（Round 5；0 LLM）

- `data_360/`：archive 360d + REST；Step2 **BTC 17,373 / XAUT 12,161**（XAUT archive 只从 2026-03-26 起）；dev/val = 14,304/3,069（BTC）、9,092/3,069（XAUT）；1.9GB；data audit `step4-data-audit-360.md`（bad_json 0；字段全非空；taker/top 仅 1411 obs；早期 BTC cross peer missing 5212）。
- 360d EMA round4：**`ema_adx28_atr2p5_age2`** = BTC 21 closed / 42.9% / **net +1.006** / gross +5.701 / fee 4.695 / PF 1.07 / worst −1.50 / maxDD −5.21；XAUT 10 closed / 50% / **net +0.679** / gross +4.593 / fee 3.915 / PF 1.10 / maxDD −4.08；funnel fill 100%；audit integrity ✅（`step4-audit360-ema-age2.md`）。
- 脆弱：BTC dev +1.388 (n18) / **val −0.382 (n3)**；XAUT dev +0.572 (n6) / val +0.107 (n4)；BTC long +5.538 vs short −4.532；trend_up +5.538 vs trend_down −4.532；ADX25–30 +5.256 vs 30+ −4.250。
- 邻域（`step4-research360-ema-robust.md`）：age1 BTC −5.19/XAUT +3.10；age3 BTC +1.33/XAUT −0.72；ADX27 BTC +1.51/XAUT −3.39；ADX29 双负；ATR2.25 BTC −8.43/XAUT +1.55；ATR2.75 BTC +1.45/XAUT −3.50。**BTC 正有邻域一致性；双 symbol 仅在所选格附近，XAUT knife-edge**。
- 其他 360d：`ema_adx28_atr2p5` BTC +0.610 / XAUT −6.270；vp round2 best BTC −18.33 / XAUT −42.24；squeeze base BTC −109.2 / XAUT −4.15。**唯一双 symbol net 正候选 = ema_adx28_atr2p5_age2；仍 thin/fragile，不称为稳健正收益。**
- 报告：`step4-strategy-research-report.md`。

## 720d 独立验证（BTC）与最终 candidate（Round 6/7；0 LLM）

- `data_720/`：BTC-only 720d archive + REST + Step2：**34,654 obs**（2024-12→2026-12，dev 31,584 / val 3,070）；data audit `step4-data-audit-720.md`（bad_json 0；字段全非空；taker/top 仅 1,410 obs；cross peer 全缺，EMA 不用 cross）。
- **old/new 划分**（2025-12-22 = data_360 BTC 起点 1766361600000）：old 为独立更早 360d；new 为原 360d 区间。
- 旧候选 `ema_adx28_atr2p5_age2`：720d BTC full 44 closed / 43.2% / **net +2.414** / gross 12.410 / fee 9.996 / PF 1.08 / maxDD −7.32；old 23 closed **+1.408** / new 21 **+1.006** → 旧/新都正；仍薄。
- **审计发现**（360d `ema_adx28_atr2p5_age2`）：ADX 25–30 +5.256 vs ADX 30+ −4.250；ADX 30+ 是 overextended 伤害 → 预注册 **ADX cap 30/31/32**（round7）验证。
- **最终 best：`ema_adx28_30_atr2p5`（BTC；min_adx=28, max_adx=30，age<=4，ATR2.5，2R，market）**：
  - 720d full：**30 closed / win 63.3% / net +19.629R / gross 26.440 / fee 6.810 / avgR +0.654 / avgWin 1.71 / avgLoss −1.16 / payoff 1.47 / PF 2.53 / worst −1.34 / maxConsecLoss 2 / maxDD −2.49 / TP-SL 19/11**。
  - old：16 closed / 68.8% / **+13.248R** / PF 3.26 / maxDD −2.44；new：14 closed / 57.1% / **+6.381R** / PF 1.92 / maxDD −2.49 → **old/new 均正**。
  - dev：28 closed / 64.3% / **+19.147R** / PF 2.64；val：n=2 / 50% / **+0.482R** / PF 1.44（n 极小）。
  - Funnel：enter 34 / busy 4 / active 30 / filled 30 / timeout 0 / fill 100% / signal fill 88.2%；audit `step4-audit720-ema-adxcap30.md` 全部 integrity ✅。
  - 分组：long 16 **+15.465** PF 4.20 / short 14 **+4.165** PF 1.52；trend_up +15.465 / trend_down +4.165 → **两侧/两 regime 都正**；ADX 28–30 为定义内；worst −1.34、maxDD −2.49（小输、受控）。
- 邻域稳健：cap30 +19.629、cap31 +21.186、cap32 +14.014；age2 cap30 +13.273、age3 cap30 +20.306；均 old/new 正、BTC。**XAUT**：360d cap30 −4.900（age2 cap30 +1.818，age3 −0.950）→ **不稳健**；最终作为 **BTC-only candidate**，不是双 symbol。
- 其它：vp 720d BTC `vp_trend_wide1p5_adx22` −47.5R；squeeze 360d BTC −109.2R；EMA age4 无 cap +8.326R（cap 后提升到 +19.629R）。
- **结论：找到一个 BTC-only、old/new 都正、参数邻域与双侧均正的候选**；n=30、val=2、月度/未来数据仍有限 → 属于 **validated-on-720d 的 research candidate**，不是实盘承诺；0 LLM；移动止损尚未做（未来 overlay）；不改变 Step1/2/3 契约。

## 工程收口（2026-12-19）：`ema_adx_band` / `ema_adx_band_btc_v1` + symbol binding + 归档

- 最终命名：**strategy_id `ema_adx_band`**；**release/config `ema_adx_band_btc_v1`**（v1 保留）；BTC-only。
- 主线：`config/strategy_decision.yaml`（schema 2 symbol binding）→ BTCUSDT: `{strategy: ema_adx_band, release: ema_adx_band_btc_v1, read_mode: none}`；参数在 `config/strategies/ema_adx_band_btc_v1.yaml`；`read_support: [none]`。
- **XAUTUSDT 未绑定 → fail-closed**（`no strategy binding for symbol`）；待独立 XAUT 策略。不得直接复用 BTC 参数（360d XAUT cap30 −4.900R）。
- **Step3 保留 frozen 可选**：`read_mode` 属 symbol binding，不是 Step2/Step3 数据；`none` 不调用/不需要 read；`required` 被 release `read_support:[none]` 拒绝。未来 context 需另加 `optional_context`，目前没有。
- 归档：`config/research/step4/` → `research/step4/configs/`；`docs/notes/step4-*` → `research/step4/reports/`（含全部失败变体/audit/log/JSON/CSV）；研究 base `research/step4/base/strategy_decision.vp_regime.yaml`；索引 `research/step4/README.md`；最终摘要 `docs/notes/step4-btc-v1.md`。**未删除研究历史**。
- 研究 runner/audit 默认 base/variants 路径已更新；各 eval/config_validate 更新；测试 419 passed；config_validate 0/0；主线 smoke：BTC `built=1 read_mode=none`，XAUT fail-closed。
- **trailing**：未加入 v1。建议 v1.1 独立 overlay 预注册 A/B（BE after 1R / ATR trail after 1R / no-TP trail）；不改已冻结 v1。


## canonical data root 收口（2026-12-19）

- 旧 `data/`（180d + Step3 119 reads）→ `research/step4/data_180/` 归档。
- 新 **`data/` = canonical**：BTC 来自 data_720（34,654 obs；720d），XAUT 来自 data_360（12,161 obs；全部可用，2026-03-26 上市后）；`data_360/`、`data_720/` 保留 research roots。
- data audit canonical：`research/step4/reports/step4-data-audit-canonical.md`（BTC 34,654 / XAUT 12,161；bad_json 0）。
- canonical 复测最终候选：BTC 30 closed +19.629R / old +13.248 / new +6.381（与 data_720 一致）；XAUT 10 closed −4.900（不绑定，仅研究）；`research/step4/reports/step4-research-canonical-adxcap.md`。
- 主 workflow 默认 `data.root=data` 不再需要手工 `DATA_ROOT`；XAUT 仍 fail-closed。


## BTC trailing overlay 调研（Round 1/2；2026-12-19；0 LLM）

- 入场冻结 `ema_adx_band_btc_v1`；只改 exit overlay；bar close 更新 / next bar 生效 / SL-first / gap-through 按 open∓slip；fee/slip 同 v1。
- Round1（早激活 BE/ATR 1.5–2.5 at +1R/1.5R，TP/no-TP）：全部更差（best full +14.4 vs baseline +19.629）；MFE 分析：19 TP MFE 1.98–4.24R、17/19 post-exit 还有≥2R；11 SL 仅 1 MFE≥1R → 早 trail 杀赢家。
- Round2（到 +2R 才激活；floor 2R/1.5R/1R；ATR 2/2.5/3/4；no TP）：初版未建模 gap 时虚高；**gap-through 修正后**：
  - `trail_atr2p0_2r_floor2p0_notp` full +23.852（+4.22）、old 12.788（−0.46）、new 11.064（+4.68）、PF 2.86、worst −1.34、maxDD −2.49；
  - `trail_atr2p5_2r_floor1p5_notp` full +25.545（+5.92）、old 12.119（−1.13）、new 13.427（+7.05）、PF 3.00；
  - **所有 trailing 变体 old 都低于 baseline**；full 提升集中在 3 笔新段大赢家（7–9 改善 / 9–12 变差）；不稳健。
- 结论：**不采用 trailing；v1 fixed SL 2.5 ATR / TP 2R 保持；不创建 v1.1 主 release**；trailing 配置留 archive。若再解 old/new 取舍，需 partial TP at 2R + trail remaining（partial 之前留作未来，本轮未做）。
- 报告：`research/step4/reports/step4-trailing-report.md`；audit：`step4-audit-trail-atr2p0_2r_floor2p0_notp-full.*` 等；3 个 trailing 语义单测（tests/unit/test_trailing_overlay.py）。


## exit_overlay 默认 none（2026-12-19）

- `config/strategy_decision.yaml` `defaults.exit_overlay: {mode: none}`；**BTCUSDT 不 override**；resolved flat `exit_overlay={"mode":"none"}`；release `ema_adx_band_btc_v1` 无 trailing 字段。
- `exit_overlay` 的 merge 层级：defaults < release < symbol binding；`read_mode` 同理 binding。
- 主 `strategy_decision` stage 对 non-none `exit_overlay` 明确报错（research-only；尚未接执行链）；XAUT 以后按独立 binding 再议。
- fixed SL/TP 是 release params `atr_stop=2.5`/`target_r=2.0` + `ema_trend.py` 公式 → OrderIntent 固定 stop_loss/take_profit；不是硬编码、也不是 trailing。


## BTC v1 FINAL freeze（2026-12-19）

- `step4-btc-v1` tag；final audit `research/step4/reports/step4-audit-btc-v1-final.md`（canonical data；n=30，net +19.629R，PF 2.53，worst −1.34，maxDD −2.49，全部 checks ✅）。
- 冻结：`ema_adx_band` / `ema_adx_band_btc_v1`、BTC binding、read_mode none、fixed SL 2.5 ATR/TP 2R、exit_overlay default none、BTC 无 override。
- 边界：research-final，不是 live/forward validated；trailing 已研究不采用；XAUT 独立下一 track。

## XAUT 独立调研（2026-12-19；0 LLM）

- 数据：canonical XAUT 12,161 obs（2026-04→12；−23.3% 下行）；dev 9,092 / val 3,069；无 old/new；另建 1h_4h 1,396 obs（未采用）。
- 15m EMA 全系多为负（short-only ADX22 ATR2.0 −1.06R n25；long-only −12.37R）；squeeze −4.15R；vp −42R；1h_4h micro −3.8R / macro age4 short +0.59R。
- **macro 1h EMA 8/21 cross age1 short-only baseline**：full +2.968R n70（dev +2.889 / val +0.079）。
- audit 显示 extreme vol −8.04R、squeeze −6.88R、ADX30+ −7.65R 是尾部亏损源；加风险 filters。
- **最终 candidate `ema_macro_trend_xaut_v1`**：macro 1h cross age1 short-only + macro ADX≤28 + exclude extreme vol/squeeze；ATR2.0/TP2R；full **+13.917R n55** / dev +9.801 n42 / val +4.116 n13；PF1.41；worst −1.94；maxDD −6.86；audit 全 ✅（`xaut-audit-final-*`）。
- 邻域：max_adx30 +11.195 / 32 +12.530；exvol_exp +11.483；age2 +9.303；无 filter +2.968 → dev/val 均正。
- 风险：short-only + 9mo 下行；n小；月度混合；filters 有 post-hoc；fee 19.5R；不 live。已绑定 XAUTUSDT → `ema_trend` / `ema_macro_trend_xaut_v1` / read_mode none；报告 `step4-xaut-strategy-report.md`、`docs/notes/step4-xaut-v1.md`。


## Multi-strategy portfolio phase 1（2026-12-19；0 LLM）

- config: `symbols.<SYM>.strategies: [{strategy, release, priority, read_mode, exit_overlay}]` + `portfolio:{max_positions:1, selection:priority}`；legacy single binding 兼容；主线改为 list 形式（每 symbol 仍 1 release）。
- `src/pipeline/strategy_decision/portfolio.py`：one-symbol-one-order priority arbitration simulator；flat 按 priority；suppressed_busy while position（含 exit bar）；owner-only exit；fixed SL/TP；gap handling；selected/suppressed/owner records。
- `scripts/step4_portfolio_research.py`；`tests/unit/test_portfolio_priority.py` 4 tests；single portfolio reproduces BTC +19.629R / XAUT +13.917R；426 tests passed；config 0/0。
- `strategy_decision` stage 对 multi binding 明确报错（不静默只跑 top）；dashboard/live 尚未接（phase2）。


## Multi-strategy portfolio phase 2 — 无状态 Step4 输出（2026-12-19；0 LLM）

- 新 `portfolio_output.py`：candidates（priority 升序）+ `selected`（最高优先级合法 enter）+ `suppressed_by_priority`；**无 busy/owner/仓位状态**；不输出多张可执行订单。
- 新 artifact `portfolio_decision`（`portfolio_decision/v1`；`stateless:true`）；key=`portfolio_decision_key(obs, binding_hash, read_key)`；binding_hash 含 release/priority/read/risk/cost/pending。single 仍写 `strategy_decision` 不变。
- stage multi binding：`build_decision`/`run` 走 portfolio_decision；`mode=portfolio`；phase1 的 multi raise 已移除；非 none exit_overlay 明确报错；`portfolio.py` stateful simulator 保留仅作研究/回测，不是 stage 依赖。
- tests: `tests/unit/test_portfolio_output.py` 3 tests + phase1 4 tests；**429 tests passed**；config 0/0；单策略行为不变。
- 未改 order management / live loop / dashboard（下一阶段消费 selected；busy/owner 属执行层）。


## Step4 post-trade outcome audit（2026-12-19；0 LLM）

- 新独立 stage `src/stages/portfolio_outcome_audit.py` + `src/pipeline/strategy_decision/outcome_audit.py`；输入 `portfolio_decision.selected`（兼容 single `strategy_decision` enter）+ 未来 raw；Step4 fixed SL/TP / market next-open / SL-first / gap-through / fee-slip 口径。
- 新 artifact `portfolio_outcome_audit`（`portfolio_outcome_audit/v1`）；key=`portfolio_outcome_audit_key(source_key, symbol, audit_params_hash, basis='selected_decision')`；只写 resolved tp/sl；hold/pending/open 不写；幂等。
- `basis=selected_decision`、`counterfactual=true`、`execution_ref=null`；**不读 order management busy/owner/实际成交**；actual execution audit 随后续 execution_ref。
- 旧 `src/stages/audit.py` 不动；order management/live/dashboard/evolution 不改；6 tests; full **435 passed**; config 0/0。

# Step1–3 新根运行 & Step3 standalone 质量报告（2026-12-19）

> 范围：Step4 暂停；Step1/2 0 LLM；Step3 standalone（v1.1 预注册 120 reads → gate FAIL → 一次 v1.2 修复 → 同一 120 reads 重跑）→ gate **未通过方向/校准**；不再烧 LLM。
> 计划：`step1-3-final-plan.md`；采样预注册：`step3-standalone-selection.json`；旧 `backtest/` 保留未删。

## 0. 结论摘要

- **Step1 新根**：`data/`，15m_1h，BTCUSDT+XAUTUSDT，**~180d**（Vision archive + REST 近 30d taker/top LS）；`freeze_raw_data ok=True`；`config_validate` 0/0。
- **Step2**：**17,434 observations**（8717/symbol；schema 1；ts 06-20→12-18）；0 LLM；1.1GB。
- **Step3 v1.1**：首次 101/120 成功；再试失败项后 116/120；grounding 116/116；语义抽查好；**方向 42/101=41.6% 低于 base（always-long 51.5% / majority 53.5%）**、retry 50/116=43.1% → **gate FAIL**。
- **Step3 v1.2（唯一修复轮）**：首次 **115/120（95.8%）**；再试失败项后 **119/120（99.2%）**；retry 30/119=25.2%；grounding 119/119；语义抽查好；方向 **23/54=42.6%**，vs always-long 44.4% / majority 57.4%；XAUT 8/29=27.6%；neutral 65/119=54.6%，方向样本只剩 54；confidence 只落在 0.5–0.6（43.4%）→ **方向/校准仍不达标，无法验证方向准确性**。
- **判定**：`v1.2` **不是**“已证实的稳定高质量方向 read”；只可作为**事实型 scenario / risk 上下文**（若 owner 接受），**不能**作为 Step4 `read_mode=required` 的方向过滤器；Step4 继续暂停。按计划已用完唯一修复轮，**停止再烧 LLM**。
- **LLM 成本**（成功 artifact 记录，失败 attempts 未计）：v1.1 3,845,592 + v1.2 3,486,457 = **7,332,049 tokens**；失败 attempts 未计约 1M+ → 实际约 **8.3M tokens**；按历史 flash 账单量级粗估 **约 ¥30–120**（实际以 DeepSeek 账单为准；总预算上限 **¥200** 未突破）。
- **旧数据**：`backtest/` 本轮未删；新根 Step1/2 已通过 QA；建议 owner 审阅报告后、确认不再需要旧根对照时再删/归档（旧根不是新 flow 依赖）。

## 1. Step1 新根数据（0 LLM）

- root：`data/`；profile：`15m_1h`（legacy 15m/1h；决策网格 30m）；symbols：BTCUSDT + XAUTUSDT；目标 180d（to=2026-12-18T00:00Z）。
- 来源：
  - Vision archive：`scripts/backfill_archive.py --fresh --profile 15m_1h --total-days 180 --to 2026-12-18T00:00:00Z --apply`（we patched `--fresh` 允许 legacy 15m_1h 空新根；只影响 archive 下载/写入，不改 Step1/2 契约）。
    - BTC：15m 18624 / 1h 4680 / OI 4680 / LS 4680 / funding 534；XAUT：15m 18720 / 1h 4680 / OI 4680 / LS 4680 / funding 1067。
    - 注意：BTC 12-09 一天 archive 下载 000 → 由 REST 补上；archive 对当前 2026-12 月无数据（12-18 及以后 404）→ REST 补最新。
  - REST：`history BTC XAUT --data-root data --days 30` → 最新 bars、taker/top LS（705/706 小时行）、missing 12-09、最新 OI/LS/funding。
- 最终覆盖：
  - 15m：18777 each（`2026-06-06 00:00 → 2026-12-18 14:00` UTC）；1h：4694 each（→12-18 13:00）。
  - OI/LS：4695 each（06-06→12-18 14:00）；taker LS 705、top LS 706（仅近 ~29.4d，旧段缺）；funding BTC 587 / XAUT 1173；liquidations 无公开源。
- QA：`scripts/freeze_raw_data.py --root data --out docs/notes/data-v2-manifest.json` → **ok=True**；`config_validate` 0/0；旧 `backtest/` untouched。

## 2. Step2 全量 Observation（0 LLM）

- `DATA_ROOT=data python3 -m src.stages.observation BTC --all --workers 8` → 8717（169.99s）；XAUT → 8717（155.00s）；**合计 17,434**；数据根 1.1GB。
- 校验：全量 JSON 可读；ts/key 唯一；schema=1；ts 范围 `2026-06-20 00:00 → 2026-12-18 14:00` UTC（每 sym 8717 个 30m ts）。
- 抽样 regime（每 sym 88）：BTC trend_down 37 / trend_up 23 / range 28；XAUT trend_down 41 / trend_up 23 / range 24。
- quality：liquidations unavailable（全部）；旧段 optional taker/top LS 缺失（~80% 样本）；近段有 taker/top。无 blocking issue。
- 旧根对比：1411 ts / 29d → 新根 8717 ts / ~181d（6.2×）；**Step1/2 契约未变**。

## 3. Step3 standalone v1.1（预注册 120 reads；gate FAIL）

- 采样（读前预注册，commit `926fbd1d`）：120 = BTC 60 + XAUT 60；6 个时间层 × 每 symbol 10；seed=20261219；eligible cutoff = max_ts−8h；`step3-standalone-selection.json`。
- 运行：`scripts/run_step3_standalone_reads.py`；v1.1 首轮 101/120 成功（59.4min；19 失败），失败项重试一次后 116/120（+8.1min；4 持续失败）；含重试 read 50/116=43.1%；attempts 166；成功 read usage **3,845,592 tokens**（失败 attempts 未计）。
- 结果（`step3-standalone-eval-v11.md`）：
  - grounding 116/116 pass；语义 24 条人工抽查：无清晰高严重度假造；7/116 自动数值 flags 多为百分比/单位口径（OI change %、Williams %R、价格逗号等）。
  - **方向（primary，directional n=101）**：hits 42 = **41.6%**；always-long 52/101=51.5%；majority 54/101=53.5%。
    - micro 12/32=37.5%；macro 7/20=35.0%；both 23/49=46.9%；
    - BTC 27/53=50.9%；XAUT 15/48=31.2%；
    - regime：range 4/17=23.5%；trend_down 21/46=45.7%；trend_up 17/38=44.7%；
    - confidence：0.5–0.6 10/34=29.4%；0.6–0.7 32/66=48.5%；0.7–0.8 0/1。
  - 稳定性：首轮成功 84.2%；重试 43.1%；失败模式：invalid paths（`trend.ema.alignment`、`divergences.kind`、`oi_price_change_pct`、`volume.ratio_vs_ma`、`levels.at_price.center` 等）、key_levels price/source mismatch、evidence>21、invalid JSON。
- **Gate 结论：FAIL**（方向 & 重试稳定性）。→ 进入唯一修复轮 v1.2。

## 4. Step3 v1.2 repair（一次性汇总修复；同一 120 ts 重跑）

**变更（commit `c14f1711`；schema 不变）**：
1. prompt forward-looking bias：bias 是 horizon 前瞻判断，不是趋势复述；考虑 extended/divergence/level room；不追已走完的 move；range/choppy 默认 neutral+horizon=none；`both` 需 micro/macro 对齐；常规 confidence 0.50–0.65，extended cap 0.60。
2. path-safety cheat-sheet：EMA paths、divergence fields、valid key_levels sources、price 逐字 copy；无法验证则 omit。
3. brevity：evidence 4–8（never>10；schema 1–21）、key_levels 4–8（never>10）、risks/caveats≤5、summary 3–6 句 ≤1200 chars、scenario≤42 words。
4. `OBSERVATION_READ_VERSION` 2→3；config `retries` 保持 1；旧 v1.1 reads 归档 `/tmp/step3_v11_reads`（不混用）。

**运行**：首轮 **115/120（95.8%）**（44.9min；5 失败）；失败项重试一次后 **119/120（99.2%）**（+3.0min；1 持续失败：BTC 1796869800000，key_levels source `timeframes.macro.vp.lvn[6].price` index 不存在）；attempts 149；含重试 read **30/119=25.2%**；成功 read usage **3,486,457 tokens**（失败 attempts 未计）。

**结果（`step3-standalone-eval-v12.md`）**：
- grounding 119/119 pass；schema 119/119；语义 24 条人工抽查（12 BTC + 12 XAUT）：无清晰高严重度假造；7/119 自动数值 flags 经核对为 OI 变化百分比（存储为小数）、ATR 倍数、价格千分位、带符号 efficiency ratio 等口径，非事实错误；内部标签冲突由模型在 caveats 中记录。
- 方向（primary，directional **n=54**；neutral 65/119=54.6%）：hits 23 = **42.6%**；always-long 24/54=44.4%；majority 31/54=57.4%。
  - micro 18/44=40.9%；macro 3/5=60.0%（n=5）；both 2/5=40.0%（n=5）；secondary micro 17/44=38.6%；macro 5/5、both 0/5（n 很小）。
  - BTC 15/25=60.0%（always-long 40.0%、majority 60.0%）；**XAUT 8/29=27.6%**（always-long 48.3%、majority 51.7%）。
  - regime：range 2/7=28.6%；trend_down 14/28=50.0%（majority 53.6%）；trend_up 7/19=36.8%（majority 63.2%）。
  - confidence：0.5–0.6 23/53=43.4%；0.6–0.7 0/1；无更高桶 → **confidence 分布塌缩，无法评估校准**。

**v1.1 → v1.2 对比**：

| 指标 | v1.1 | v1.2 |
|---|---:|---:|
| 首轮成功 | 101/120 (84.2%) | **115/120 (95.8%)** |
| 重试后成功 | 116/120 (96.7%) | **119/120 (99.2%)** |
| 含重试 read | 50/116 (43.1%) | **30/119 (25.2%)** |
| recorded tokens | 3,845,592 | **3,486,457** |
| directional primary n | 101 | 54 |
| primary hit | 42/101 (41.6%) | 23/54 (42.6%) |
| always-long / majority | 51.5% / 53.5% | 44.4% / 57.4% |
| XAUT hit | 15/48 (31.2%) | 8/29 (27.6%) |
| neutral | 15/116 | 65/119 (54.6%) |
| range hit | 4/17 (23.5%) | 2/7 (28.6%) |
| confidence 0.5–0.6 hit | 29.4% | 43.4% |

**Gate 结论**：
- 稳定性/成本：**改善**（首轮失败 19→5；retry 43%→25%；tokens 下降）；但 retry 25% 仍偏高、1 条持续失败。
- 语义/事实：**通过**（24 条抽查；无高严重度；grounding 119/119）。
- 方向/校准：**不通过/未证实**——overall 42.6% 未超 always-long 44.4%，明显低于 majority 57.4%；XAUT 27.6%；confidence 无分层；neutral 54.6% 后方向样本仅 54（n 很小）。
- **总评：Step3 v1.2 不是“已证实的方向 read”；只能作为事实型 scenario/risk 上下文（若 owner 接受）；不能作为 Step4 `required` 方向过滤器；Step4 继续暂停。已用完唯一修复轮，停止再烧 LLM。**

## 5. 测试 / 校验

- `pytest tests/`：**416 passed**（1 warning；含 Step3 tests 15 项）；`config_validate` 0/0。
- 新脚本：`select_step3_standalone.py`、`run_step3_standalone_reads.py`、`audit_step3_semantics.py`、`eval_observation_read.py` 扩展 per-symbol/regime；`backfill_archive.py --fresh` legacy 支持（已实际跑通）。
- 数据 QA：freeze ok；全量 obs JSON 可读、唯一 ts/key；manifest `data-v2-manifest.json`。

## 6. LLM 成本 & 时间

| 阶段 | 成功 reads | recorded tokens | attempts（artifact） | 时间 |
|---|---:|---:|---:|---:|
| v1.1 首轮 + 失败重试 | 116 | 3,845,592 | 166 | 59.4 + 8.1 min |
| v1.2 首轮 + 失败重试 | 119 | 3,486,457 | 149 | 44.9 + 3.0 min |
| **合计** | **235** | **7,332,049** | **315** | **~115 min** |

- 失败 attempts（v1.1: 首轮19×2 + 重试4×2 = 46；v1.2: 首轮5×2 + 重试1×2 = 12）**未计入** usage；按单次 ~20k 估约 **1.0–1.3M tokens** → 实际约 **8.3–8.6M tokens**。
- 按此前 flash 账单经验（3.9M tokens 约个位数美元）粗估：**约 ¥30–120**（实际以 DeepSeek 账单为准；**总预算上限 ¥200 未被突破**，但已用掉计划的大部分）。
- 时间：Step1+2 约 7–8min + Step3 两轮 ~115min。

## 7. 旧数据删除 / 下一步

- **旧 `backtest/` 本轮未删**；新根 Step1/2 QA 已通过，旧根不再被新 flow 依赖。建议：**owner 审阅本报告后**再删/归档旧根（或确认不再需要对照）；删除前保留可回退。旧 `data-v1-manifest`/docs 保留历史记录。
- **增量 read 复用**：同 root/Step1-2/v1.2 下，以后新增 ts 只新增 read，不会重跑旧 119；若再改 prompt/version 则旧 read 不混用，需重读；Step1/2 无需重跑（除非 raw/obs 变）。
- **下一步（需 owner 决定，不再自动烧 LLM）**：
  1. 接受 v1.2 为**非方向 read**（scenario/risk 上下文）→ 可在 Step4 设计 optional/context 用途；**不要**用于 required 方向过滤。
  2. 若要方向准确性：这是 read 的核心假设问题（bias 跟宏观 trend、XAUT 反向、range 差、confidence 塌缩），不是再修 prompt 一轮能保证；需要更多 pre-registered reads / 定义可预测 horizon / 或换 label；先不做，避免过拟合。
  3. Step4 baseline 仍为负（旧根 40 closed / net −31.745R；read A/B 无改善）→ Step4 继续暂停；等 Step3/策略假设都明确后再重启。

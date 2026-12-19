# Step4 grid 15m pilot — 1×micro vs 30m baseline（2026-12-19）

> **范围：30 天 pilot（2026-11-19T00:00Z → 2026-12-19T00:00Z，数据到 2026-12-18 22:30Z）**；不是完整 720d BTC / 9mo XAUT v1 的重新验证。
> 目的：验证 `micro × N` 可配置 + 独立 15m root + 15m decision/outcome audit 流程；先看 15m 是否值得做 full revalidation。
> **重要修正（同日）**：下方“独立 selected”表按每笔 selected 独立统计（不是 live 可实现收益）；v1 全量口径与 live 是 **one-position / busy**。补充 one-position 对比后，**15m 的额外信号大部分被 busy 跳过，accepted closed 没有增加，XAUT accepted net 反而更低**——结论改为：**不建议切 15m；full revalidation 也不建议现在做**。
> 0 LLM；selected decision counterfactual（`portfolio_outcome_audit`），不是 actual execution。

## 配置 / 路径

| 项 | 30m baseline | 15m pilot |
|---|---|---|
| profile | `15m_1h`（micro 15m × **2** = 30m） | **`15m_1h_m15`**（micro 15m × **1** = 15m；`decision_micro_bars: 1`） |
| data root | `data/`（canonical，已有 raw + 30m observations/decisions/audits） | **`data_15m/`**（独立 root；`history` 为 canonical raw 的 symlink；manifest 绑定新 profile/grid；gitignored） |
| observations | canonical 30m | `data_15m/<SYM>/observation/`（30d 窗口） |
| decisions | `data/<SYM>/strategy_decision/`（30d 窗口新建；v1 全量 30m 结果不变） | `data_15m/<SYM>/strategy_decision/` |
| outcome audit | `data/<SYM>/portfolio_outcome_audit/` | `data_15m/<SYM>/portfolio_outcome_audit/` |
| 过程日志 | `data/logs/app.jsonl` | `data_15m/logs/app.jsonl` |
| 对比 JSON/MD | — | `research/step4/grid15m/pilot_30d_comparison.{json,md}` |
| 对比脚本 | — | `scripts/step4_grid_compare.py` |

配置：`config/timeframes/15m_1h_m15/{profile.yaml,distill.yaml}`；`decision_micro_bars` 加入 profile（`15m_1h`=2，`15m_1h_m15`=1，`1h_4h`=4）；`profile.py` 校验 `micro × N == decision_interval_minutes`，并返回 `decision_micro_bars`。**未改 canonical 30m 数据/既有 v1 结论**；30m baseline 30d 窗口的 decisions/audits 是本次新建到 `data/`（在既有 30m 网格上）。

## 结果 A — independent selected（仅研究对照，不是 live 可实现）

> `portfolio_outcome_audit` 的 selected counterfactual 每笔独立；没有 owner/busy。**绝对 netR 翻倍是因为独立交易数翻倍，不代表 live 能拿到。**

| 指标 | BTC 30m | BTC 15m | XAUT 30m | XAUT 15m |
|---|---:|---:|---:|---:|
| total decisions | 1438 | 2875 | 1437 | 2874 |
| enter | 2 | 4 | 15 | 29 |
| resolved n | 2 | 4 | 13 | 25 |
| unresolved enter (open 等) | 0 | 0 | 2 | 4 |
| **net R** | +0.774 | **+1.558** | +3.788 | **+7.033** |
| avg R | +0.387 | +0.389 | +0.291 | +0.281 |
| win rate | 50.0% | 50.0% | 46.2% | 48.0% |
| PF | 1.700 | 1.707 | 1.454 | 1.455 |
| worst R | −1.106 | −1.106 | −1.306 | −1.376 |
| **maxDD R** | −1.106 | **−2.205** | −5.734 | **−10.182** |
| gross R | 0.978 | 1.957 | 6.656 | 12.450 |
| fee R | 0.204 | 0.399 | 2.868 | 5.418 |
| fee / gross | 20.9% | 20.4% | 43.1% | 43.5% |
| TP / SL / timeout | 1 / 1 / 0 | 2 / 2 / 0 | 6 / 5 / 2 | 12 / 9 / 4 |

## 结果 B — one-position / busy accepted（v1 全量 audit 与 live 的真实口径）

`scripts/step4_grid_compare_one_position.py` 复用 `eval_strategy_decision._simulate_symbol`（单 symbol 一次最多 1 个 pending/open；持仓/挂单期间新 signal → `skipped_busy`）。JSON：`research/step4/grid15m/pilot_30d_one_position.json`。

| 指标 | BTC 30m | BTC 15m | XAUT 30m | XAUT 15m |
|---|---:|---:|---:|---:|
| decisions | 1438 | 2875 | 1437 | 2874 |
| enter signals | 2 | 4 | 15 | 29 |
| **busy skipped** | 1 | 3 | 8 | 22 |
| open_end | 0 | 0 | 1 | 1 |
| **accepted closed** | **1** | **1** | **6** | **6** |
| **accepted net R** | −1.105 | −1.105 | **+2.176** | **+1.442** |
| accepted avg R | −1.105 | −1.105 | +0.363 | +0.240 |
| worst | −1.105 | −1.105 | −1.306 | −1.376 |
| maxDD | −1.105 | −1.105 | −2.444 | −2.430 |
| fee R | 0.106 | 0.106 | 1.389 | 1.396 |

**结论（按 live 可实现口径）**：
- 15m 的 enter 数 2×，但 **busy skip 也 2–3×**；accepted closed 没有增加（BTC 1 vs 1，XAUT 6 vs 6）；
- XAUT accepted net **+2.176 → +1.442**，avgR **+0.363 → +0.240**（pilot 小样本，但方向偏负）；
- BTC 两套都只有 1 笔 accepted（−1.105），没证据；
- 之前的“独立 selected 净R翻倍”是 **counterfactual 独立交易**的算术，不是 one-position live 可实现结果。
- **不能因为 per-trade edge 差不多就切 15m**：one-position 下额外机会被 busy 吃掉；15m 还可能把 accepted 交易换成更差的那批。
- full 15m revalidation：pilot 的 busy 口径已是负 gate；full 预计 ~1–2h、5–6GB，**目前不建议投入**；如果你坚持“不放过”，我可以再跑，但先不作为切换依据。

## 解读（独立 selected 表的补充）

1. **15m ~2× decisions / enter / resolved**（符合 1× vs 2× grid）；绝对 net R 也差不多翻倍。
2. **但 per-trade edge 基本没变**：avg R BTC 0.387→0.389、XAUT 0.291→0.281；PF 1.700→1.707 / 1.454→1.455；worst 相近；胜率略变但样本小。
3. **代价也翻倍**：fee R BTC 0.204→0.399、XAUT 2.868→5.418；maxDD BTC −1.11→−2.20、XAUT −5.73→−10.18；XAUT timeout 2→4。
4. BTC 只有 2 vs 4 笔 resolved，XAUT 13 vs 25 笔，30d 窗口 → **样本太小，不足以证明 15m 更好/更差**；XAUT 仍 short-only + 同一 regime。
5. 15m 目前看更像“**同一 per-trade edge 下更多机会/更多费用/更多回撤**”，不是新 alpha；不能因为绝对 net R 翻倍就切换 live。
6. 30m unresolved XAUT 2、15m unresolved XAUT 4 未进入 resolved 指标；open 仓位需未来数据；不影响已 resolved 对比，但说明 15m 更多在途。

## 结论 & 下一步

- **不把 live v1 切换为 15m**；live 默认仍用当前 profile 的 30m（`15m_1h`）。
- **full 15m revalidation：暂不建议做**（pilot 的 one-position accepted 已是负 gate；成本 ~1–2h、5–6GB）。如你坚持要 full 以彻底排除，我可以跑；但 pilot 已说明“更多机会”在 one-position 下不成立。
- 如果未来 full/更多证据仍显示同样结果：15m 只是更多 busy/更碎机会 → 保持 30m 或走更保守 risk/成本门禁；不能直接 switch。
- 15m root 只建了 pilot 窗口（30d），**不是 full 15m root**；full 时会继续使用 `data_15m`（独立）并补齐；不要与 30m 混。
- 本次与 15m 无关的 live A / BinanceMarginBroker 尚未开始（前置 grid 验证完成后再做；或按你指示并行）。

## 复现命令

```bash
# 15m root already: data_15m (history symlink -> data/<SYM>/history; manifest profile 15m_1h_m15)
# 15m observations / decisions (window)
DATA_ROOT=data_15m TIMEFRAME_PROFILE=15m_1h_m15 python3 -m src.stages.observation BTC --from 2026-11-19T00:00:00Z --to 2026-12-19T00:00:00Z --workers 8
DATA_ROOT=data_15m TIMEFRAME_PROFILE=15m_1h_m15 python3 -m src.stages.strategy_decision BTC --from 2026-11-19T00:00:00Z --to 2026-12-19T00:00:00Z
DATA_ROOT=data_15m TIMEFRAME_PROFILE=15m_1h_m15 python3 -m src.stages.portfolio_outcome_audit BTC
# 30m baseline (same window; canonical root)
DATA_ROOT=data TIMEFRAME_PROFILE=15m_1h python3 -m src.stages.strategy_decision BTC --from 2026-11-19T00:00:00Z --to 2026-12-19T00:00:00Z
DATA_ROOT=data TIMEFRAME_PROFILE=15m_1h python3 -m src.stages.portfolio_outcome_audit BTC
# compare
python3 scripts/step4_grid_compare.py --a data --b data_15m --a-label 30m --b-label 15m \
  --symbols BTCUSDT,XAUTUSDT --from 2026-11-19T00:00:00Z --to 2026-12-19T00:00:00Z \
  --out-json research/step4/grid15m/pilot_30d_comparison.json --out-md research/step4/grid15m/pilot_30d_comparison.md
```

# Step4 grid 15m pilot — 1×micro vs 30m baseline（2026-12-19）

> **范围：30 天 pilot（2026-11-19T00:00Z → 2026-12-19T00:00Z，数据到 2026-12-18 22:30Z）**；不是完整 720d BTC / 9mo XAUT v1 的重新验证。
> 目的：验证 `micro × N` 可配置 + 独立 15m root + 15m decision/outcome audit 流程；先看 15m 是否值得做 full revalidation。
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

## 结果（resolved selected counterfactual）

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

## 解读

1. **15m ~2× decisions / enter / resolved**（符合 1× vs 2× grid）；绝对 net R 也差不多翻倍。
2. **但 per-trade edge 基本没变**：avg R BTC 0.387→0.389、XAUT 0.291→0.281；PF 1.700→1.707 / 1.454→1.455；worst 相近；胜率略变但样本小。
3. **代价也翻倍**：fee R BTC 0.204→0.399、XAUT 2.868→5.418；maxDD BTC −1.11→−2.20、XAUT −5.73→−10.18；XAUT timeout 2→4。
4. BTC 只有 2 vs 4 笔 resolved，XAUT 13 vs 25 笔，30d 窗口 → **样本太小，不足以证明 15m 更好/更差**；XAUT 仍 short-only + 同一 regime。
5. 15m 目前看更像“**同一 per-trade edge 下更多机会/更多费用/更多回撤**”，不是新 alpha；不能因为绝对 net R 翻倍就切换 live。
6. 30m unresolved XAUT 2、15m unresolved XAUT 4 未进入 resolved 指标；open 仓位需未来数据；不影响已 resolved 对比，但说明 15m 更多在途。

## 结论 & 下一步

- **不把 live v1 切换为 15m**；live 默认仍用当前 profile 的 30m（`15m_1h`）。
- 是否做 **full 15m revalidation（BTC 720d / XAUT 9mo）**：pilot 显示 per-trade edge 没有提升、费用/DD 翻倍；full 成本约 ~1–2h（15m observations 93k + 15m decisions ~70k + audits；root ~5–6GB），**建议只在你想确认“更多机会是否值得”时做**；pilot 先作为 gate。
- 如果 full 仍显示同样 per-trade edge，15m 只是放大 exposure → 应保持 30m，或用更保守 risk/成本门禁；不能直接 switch。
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

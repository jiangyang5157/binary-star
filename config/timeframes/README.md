# Timeframe Profiles

`config/timeframes/<id>/{profile.yaml, distill.yaml}` 是周期配置的单一来源；每个 profile 显式声明 micro/macro、decision interval、窗口、pending、derived lookbacks、read mode 与 strategy defaults。

## 当前状态（2026-12-19）

| id | 状态 | 数据根 | 说明 |
|---|---|---|---|
| **`15m_1h`** | **当前主线 / canonical** | `data/` | micro 15m / macro 1h；`decision_micro_bars: 2` → **30m grid**；BTC 720d + XAUT 全部可用；Step2 Observation 已构建；当前 live 默认；`config/strategy_decision.yaml` 的 BTC/XAUT releases 都跑此 profile |
| `1h_4h` | 研究 profile（当前无 root） | —（需新建独立 root） | micro 1h / macro 4h；曾用于 XAUT 高周期研究（`data_xaut_1h4h/` 已删）；如果再用，`backfill_archive --timeframe 1h_4h --fresh ...` 建新 root，**不可与 `data/` 混用** |
| **`15m_1h_m15`** | **15m pilot research grid** | **`data_15m/`**（独立；raw history symlink 到 canonical） | micro 15m × **1** = 15m；`decision_micro_bars: 1`；30d pilot only；**不可与 30m `data/` 混用**；见 `research/step4/reports/step4-grid15m-v1-pilot.md` |
| `15m_1h_v2` | **legacy research shadow** | —（旧 `/tmp` shadow 已退役） | 仅旧 `feature`/`distill` v2 实验与旧测试；**不参与当前 Step1–4**；建议随旧 `distill`/`feature` 退役后归档/删除 |
| `1h_4h_v2` | **legacy research shadow** | — | 同上 |

> `data/` 是 canonical；`data_360/`、`data_720/`、`data_xaut_1h4h/`、`backtest_1h_4h/`、`backtest/` 已删除（历史证据见 `research/step4/`）。
> profile 是 Step1–2/策略运行的时间粒度配置；Step4 的 symbol/策略/优先级/read_mode/exit_overlay 在 `config/strategy_decision.yaml`（symbol binding），不在此处。

## 切换 / 新 profile

```bash
# 查看当前 profile/数据根来源
python3 -m src.pipeline.profile status

# 新数据根：必须独立；manifest 绑定 profile/scheme；不可与 data/ 混用
DATA_ROOT=data_xaut_1h4h TIMEFRAME_PROFILE=1h_4h \
  python3 scripts/backfill_archive.py --fresh --profile 1h_4h --total-days 360 \
  --to 2026-12-18T00:00:00Z --symbols XAUTUSDT --apply

# 新 profile 脚手架（研究/其他周期用）
python3 -m src.pipeline.profile init <new_id> [--from <base>]
python3 -m src.pipeline.profile validate
```

- 环境变量：`DATA_ROOT` / `TIMEFRAME_PROFILE`；`--data-root` / `--timeframe`（旧 `--profile` 兼容）。
- `15m_1h` 是唯一当前主线；其他 profile 不要作为默认写在 `config/system.yaml`。
- **v2 profiles**（`15m_1h_v2` / `1h_4h_v2`）仅 legacy `feature`/`distill` v2 旧实验（旧测试仍会读取）；新 Step2 Observation 不读 distill，不依赖 v2；后续清理 legacy 时一并处理（见 `TODO.md`）。

## Step2 Observation

- 全局参数/阈值：`config/observation.yaml`；per-profile 覆盖：`config/timeframes/<id>/observation.yaml`（可选，当前无）。
- 校验：`python3 scripts/config_validate.py`。
- 构建：`python3 -m src.stages.observation <SYMBOL> --ts ... [--timeframe ...] [--data-root ...] [--no-write]`。
- 跨品种：`config/system.yaml data.cross_assets`（同 root）；Snapshot：`python3 scripts/snapshot.py <SYMBOL> --ts ... [--png]`。
- 当前 Step4 的 symbol/策略/release/priority/read_mode 不在 timeframes；见 `config/strategy_decision.yaml`。


## Cleanup 2026-12-19

- `15m_1h_v2` / `1h_4h_v2` removed (legacy LLM/feature profiles).
- Kept: `15m_1h` (canonical 30m), `15m_1h_m15` (15m pilot), `1h_4h` (research profile; no root).

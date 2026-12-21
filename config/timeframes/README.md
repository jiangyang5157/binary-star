# Timeframe Profiles

`config/timeframes/<id>/{profile.yaml, distill.yaml}` 是周期配置；每个 profile 显式声明 micro/macro、decision interval、窗口、pending、derived lookbacks 与 strategy defaults。

## 当前状态（2026-12-20 — 15m unified）

| id | 状态 | 数据根 | 说明 |
|---|---|---|---|
| `15m_1h` | 历史 30m profile（旧 baseline；无数据根） | —（data/ 已删） | micro 15m / macro 1h；`decision_micro_bars: 2` → 30m grid；旧 30m 数据已删除；仅保留配置供历史研究对照 |
| **`15m_1h_m15`** | **当前主线 / canonical** | **`data/live_fut_15m/`**（raw history 实际 15m/1h） | micro 15m × **1** = 15m；`decision_micro_bars: 1`；**live 与 research 统一使用**；当前 30d pilot artifacts，正在扩 360d；见 `data/live_fut_15m/README.md` |
| `1h_4h` | 研究 profile（当前无 root） | —（需新建独立 root） | micro 1h / macro 4h；曾用于 XAUT 高周期研究（`data_xaut_1h4h/` 已删）；如再用需新建独立 root，**不可与 `data/live_fut_15m/` 混用** |

> **`data/live_fut_15m/` 是 canonical**；旧 `data/`（30m）、`data_360/`、`data_720/`、`data_xaut_1h4h/`、`backtest_1h_4h/`、`backtest/` 已删除（历史证据见 `research/step4/`）；`data/live_fut_15m/` 内不要混 30m。
> profile 是 Step1–2/策略运行的时间粒度配置；当前 Step4 的 symbol/策略/优先级/read_mode/exit_overlay 在 `config/strategy_decision.yaml`（symbol binding），不在此处。

## 查看 / 校验 / 新 profile

```bash
# 查看当前 profile/数据根
python3 -m src.pipeline.profile status
python3 -m src.pipeline.profile list
python3 -m src.pipeline.profile validate

# 新 profile 脚手架（研究/其他周期用）
python3 -m src.pipeline.profile init <new_id> [--from <base>]
```

- 环境变量：`DATA_ROOT` / `TIMEFRAME_PROFILE`；`--data-root` / `--timeframe`（旧 `--profile` 兼容）。
- `15m_1h` 是唯一当前主线；其他 profile 不要作为默认写在 `config/system.yaml`。
- 历史参考：`15m_1h_v2` / `1h_4h_v2` 旧 feature/LLM profile 已删除（当前目录不存在）。

## Step2 Observation

- 全局参数/阈值：`config/observation.yaml`；per-profile 覆盖：`config/timeframes/<id>/observation.yaml`（可选，当前无）。
- 校验：`python3 scripts/config_validate.py`。
- 构建：`python3 -m src.stages.observation <SYMBOL> --ts ... [--timeframe ...] [--data-root ...] [--no-write]`。
- 跨品种：`config/system.yaml data.cross_assets`（同 root）。
- 旧 snapshot generator（`scripts/snapshot.py`、`src/pipeline/snapshot.py`）已随 legacy 清理删除；当前不提供 snapshot CLI。
- 当前 Step4 的 symbol/策略/release/priority/read_mode 不在 timeframes；见 `config/strategy_decision.yaml`。

## 注意：profile 中的 legacy 字段

- `profile.yaml` 里的 `read.mode`（`llm`/`rule_momentum`）与 `strategy_overrides.vp_range` 是旧链路遗留字段，当前 0-LLM 主线不使用；Step3/LLM 已退役。
- 但 `key_era: profile` 的 profile（`15m_1h_m15`、`1h_4h`）会把 `read_mode`/`prompt_path`/`strategy_overrides` 计入 `profile_hash`（`src/pipeline/profile.py`），进而进入 observation key；**不要随意改这些字段**，否则 `data/live_fut_15m/` 的 observation key 会失配。仅 `15m_1h` 是 `key_era: legacy`（不改 hash）。后续要清字段需单独设计 key 兼容。
- `15m_1h` 的 `distill.yaml` 是当前指标/regime/结构配置的单一来源。

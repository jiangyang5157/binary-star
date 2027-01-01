# Timeframe Profiles

`config/timeframes/<id>/{profile.yaml, distill.yaml}` 是周期物理定义；每个 profile 显式声明 micro/macro、decision interval、窗口、pending、derived lookbacks 与指标参数，并支持按需放置可选局部覆盖文件（自动与全局 `config/*.yaml` deep-merge）：
- `observation.yaml`（覆盖 `config/observation.yaml`）
- `llm_strategy.yaml`（覆盖 `config/llm_strategy.yaml`）
- `execution.yaml`（覆盖 `config/execution.yaml`）

## 当前状态（15m_1h_m15 主线 + 1h_4h 备选）

| id | 状态 | 数据根 | 说明 |
|---|---|---|---|
| **`15m_1h_m15`** | **当前实盘主线 / canonical** | **`data/live_15m_1h/`**（raw history 15m/1h JSONL） | micro 15m / macro 1h；无覆写文件，100% 沿用全局配置（统一 `llm_strategy_v3` · `decision_posture: balanced` + `70%@1.0R`） |
| **`1h_4h`** | **干净备选配置（波段）** | 独立数据根（如 `data/research_1h_4h/`，**不可与 `data/live_15m_1h/` 混用**） | micro 1h / macro 4h / HTF 1d / TimesFM `range_96h`；仅 1 行 `decision_posture: strict` + `50%@1.5R + BE 0.15` + `30s/10s` 心跳 |
| `15m_1h` | 历史 30m profile（无数据根） | — | micro 15m / macro 1h；`decision_micro_bars: 2`（30m grid）；仅保留供历史研究对照 |

> **`data/live_15m_1h/` 是 canonical**（由 `ROOT_MANIFEST.json` 锁定为 `15m_1h_m15`），不要混入其他 profile 的产物。
> profile 是 Step1–2 与策略运行的时间粒度配置；当前 Pure-LLM 策略参数（model、Light Gate、Hard Guard）在 `config/llm_strategy.yaml`，品种与执行映射在 `config/instruments.yaml`，退出策略在 `config/execution.yaml`。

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
- `15m_1h_m15` 是当前唯一默认主线（见 `config/system.yaml -> data.profile`）；其他 profile 不要作为默认写入 `config/system.yaml`。

## Step2 Observation

- 全局参数/阈值：`config/observation.yaml`；per-profile 覆盖：`config/timeframes/<id>/observation.yaml`（可选，当前无）。
- 校验：`python3 scripts/config_validate.py`。
- 构建：`python3 -m src.stages.observation <SYMBOL> --ts ... [--timeframe ...] [--data-root ...] [--no-write]`。
- 跨品种：`config/system.yaml -> data.cross_assets`（同 root）。

## 注意：profile 中的 legacy hash 字段

- `profile.yaml` 里的 `read.mode` 与 `strategy_overrides.vp_range` 是旧链路遗留字段，当前 Pure-LLM 主线在运行时不使用它们。
- 但 `key_era: profile` 的 profile（`15m_1h_m15`、`1h_4h`）仍会把 `read_mode`/`prompt_path`/`strategy_overrides` 计入 `profile_hash`（`src/pipeline/profile.py`），进而进入 observation key；**不要随意改这些字段**，否则 `data/live_15m_1h/` 的 observation key 会失配。仅 `15m_1h` 是 `key_era: legacy`（不改 hash）。后续要清字段需单独设计 key 兼容。
- `15m_1h_m15/distill.yaml` 是当前指标/regime/结构配置的单一来源。

# Timeframe Profiles

`config/timeframes/<id>/{profile.yaml, distill.yaml}` 是周期配置的单一来源。每个 profile 显式声明 micro/macro（固定 2 个）、decision interval、窗口、pending、derived lookbacks、read mode、strategy defaults；`key_era` 决定键空间（只有 `15m_1h` 是 legacy）。

| id | 状态 | 数据根 | 用途 / 说明 |
|---|---|---|---|
| `15m_1h` | **生产默认 / FROZEN** | `backtest/` | key_era=legacy（旧 research/read/decision/audit key 不变）；唯一允许 apply/evolution 写回 |
| `1h_4h` | 备选 profile | `backtest_1h_4h` | key_era=profile；rule_momentum read；用于 profile 切换测试/历史研究 |
| `15m_1h_v2` | research shadow | `/tmp/bs_15m_1h_v2` | schema v2 富蒸馏 + 更长 derived lookbacks；只读/探索；**不可写回**；`/tmp` ephemeral |
| `1h_4h_v2` | research shadow | `/tmp/bs_1h_4h_v2` | 同上（1h/4h）；只读/探索 |

## 切换（推荐流程）

```bash
# 查看当前状态（profile 来源 / 数据根 / manifest / 覆盖 / 是否可写回）
python3 -m src.pipeline.profile status

# 方式 A：export（推荐，不改全局配置；适合并行/脚本）
python3 -m src.pipeline.profile use 1h_4h --print-env
export TIMEFRAME_PROFILE=1h_4h
export DATA_ROOT=backtest_1h_4h
python3 -m src.stages.history BTC XAUT --no-fetch     # 校验根/覆盖；首次需先采集或 backfill_archive

# 方式 B：单命令（仅 history 支持 --profile/--data-root；其它 stage 走 env/config）
python3 -m src.stages.history BTC XAUT --profile 1h_4h --data-root backtest_1h_4h

# 方式 C：改 system.yaml 默认（影响所有进程；env 优先于它，注意 profile use 的 env 警告）
python3 -m src.pipeline.profile use 1h_4h
```

- **每个 profile 必须独立数据根**：`manifest.json` 绑定 profile/scheme；混用会 `ManifestMismatch`。
- **新周期脚手架**：`profile init <new_id> [--from <base>]` → 改 `profile.yaml`/`distill.yaml` → `profile validate` → `backfill_archive.py --timeframe <id> --fresh ...` → `calibrate_profile.py` / `eval_profile_run.py`。
- **研究 profile**：`research: true` + `shadow_root`；`profile use` 会警告；`writeback=false`（apply/evolution 拒绝）。
- **symbol 切换**：`config/instruments.yaml` 注册表为唯一来源；`history` 接受 `BTC`/`BTCUSDT`/`XAUT` 等（`common.resolve`），未注册 symbol 直接报错并列出已注册；支持一次一个或多个 symbol。
- **长历史**：REST 只能回补 ~30d 的 OI/LS/比例；更早走 `scripts/backfill_archive.py`（Binance Vision 归档；仅追加更早行；默认 dry-run）。liquidations 无公开市场数据，固定缺失/按 `false` 处理。

## Step 2 Observation 配置

- 全局参数/阈值：`config/observation.yaml`（所有 profile 共用）。
- 可选 per-profile 覆盖：`config/timeframes/<id>/observation.yaml`（深合并；当前无，按需新增）。
- 校验：`python3 scripts/config_validate.py`（含各 profile 的 observation 配置校验）。
- 新 Stage 2：`python3 -m src.stages.observation <SYMBOL> --ts ... [--timeframe ...] [--data-root ...] [--no-write]`（见 `docs/notes/design-step2-observation.md`）。
- 跨品种集合：`config/system.yaml data.cross_assets`（同 root 对齐；用于 cross_asset 观测）；Snapshot：`python3 scripts/snapshot.py <SYMBOL> --ts ... [--source observation|raw] [--png]`。

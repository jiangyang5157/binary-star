# Step 1 + Step 2 最终 code review 与冻结记录（2026-12-19）

**结论：Step 1（Data v1）与 Step 2（Observation v1 + snapshot/obs_chart）可以 FINALIZED / FROZEN，等 Step3 设计。**
本记录是冻结依据；冻结基线上一次功能提交 `497e20e9` + 本次 review 提交（`git log -1` 即冻结基线）；全量 tests / config_validate 结果见 §5。

## 1. 冻结范围

**Step 1（raw）**
- 数据契约/布局：`<root>/<SYMBOL>/history/<interval>.jsonl` + `history/derived/<kind>.jsonl` + `<SYMBOL>/manifest.json`；append-only、first-write-wins、只收已收盘；`docs/notes/data-v1.md`。
- 代码：`src/stages/history.py`、`src/store/history.py`（含 `HistoryCache`）、`src/pipeline/data.py`、`src/pipeline/data_qa.py`、`src/pipeline/profile.py`、`src/utils/env_switch.py`、`src/stages/common.py`、`scripts/config_validate.py`、`scripts/freeze_raw_data.py`、`scripts/data_inventory.py`。
- 配置：`config/system.yaml data.*`（root/profile/cross_assets/derive）、`config/timeframes/<id>/profile.yaml`、`config/instruments.yaml`、`config/timeframes/README.md`。
- 当前数据：`backtest/`（参考旧根；未改）；新根重拉按 `post-finalize-todo.md`，属于数据操作不是契约变更。

**Step 2（Observation v1）**
- Observation artifact/key/schema：`src/pipeline/observation/`、`src/stages/observation.py`、`config/observation.yaml`（含可选 `micro:`/`macro:` 覆盖）、`docs/notes/design-step2-observation.md`。
- Snapshot/图表：`src/pipeline/snapshot.py`、`src/pipeline/obs_chart.py`、`scripts/snapshot.py`、`docs/notes/snapshot-generator.md`；**只有 Observation JSON + overlay PNG，无文本 digest**。
- 数据清单/样例/校准记录：`docs/notes/data-inventory.md`、`samples/`、`docs/notes/step2-calibration.md`。
- 旧 `feature`/`read`/`decision`/`distill`/`chart.py` **不在本次冻结范围**，仍为 legacy reference，待 Step3/full flow 后按 `future-cleanup.md` 清理；本次未改其行为/key。

## 2. Review 重点：symbol / 大-小周期 / timeframe 灵活支持

| 维度 | 检查/证据 | 结论 |
|---|---|---|
| symbol 短名/全名 | `common.resolve`→`resolve_symbol`（BTC→BTCUSDT、小写/全名、不重复追加 quote）；`test_symbol_resolution.py`；history 校验 instruments 注册；observation/snapshot CLI 同用 `common.resolve`；peer 资产统一 `.upper()`（config 声明 canonical） | OK |
| symbol 注册/跨品种 | `data.cross_assets` 校验注册；**本次新增**：`validate_observation_config` 与 `config_validate` 交叉检查 `observation.cross.assets` ⊆ 已注册 ∪ `system.data.cross_assets`；peer 缺失→`available=false`+quality warning 不阻塞；关闭 cross 不读 peer、不把 peer hash 纳入 key（**本次修复+测试**） | OK |
| profile 周期切换 | 4 profiles（`15m_1h` legacy / `15m_1h_v2` / `1h_4h` / `1h_4h_v2`）`config_validate` 全部 OK；`TIMEFRAME_PROFILE`/`DATA_ROOT`、`--timeframe/--data-root`（`--profile` 兼容）、`profile use/status`；约定数据根/manifest 防混用 | OK |
| 大/小周期窗口 | `window_at`：micro 240 bars；macro 336/210 bars 按 profile；macro 只取**已收盘**（`macro_cutoff=ts+micro_ms-macro_ms`）；`window_bars` 来自 profile；新测试 **1h_4h 合成根 e2e**：1h/4h 窗口 240/210、observation interval、key、overlay PNG 命名/内容、不落盘 assertion | OK |
| 非法周期 | **本次新增** `profile.validate_timeframe_pair`：拒绝 `macro < micro`（否则 macro cutoff 会含未来/未收盘 bar）；`macro == micro` 允许（同收盘）；`_load_profile` 调用；`test_profile_rejects_macro_shorter_than_micro` | OK |
| micro/macro 配置 | 默认共用同一套 observation 参数（bar-based 同 bar 数→时间跨度不同；time-based 按小时口径一致）；`micro:`/`macro:` 覆盖只作用于该 tf 的指标/结构/阈值/flags；levels/positioning/cross/全局 flags 仍全局；profile observation override 可选 | OK |
| per-tf 启发式 | 本次 review 复核：`levels`/`weight` 等全局；`thresholds` 在 tf 块与 regime flags 生效（`test_per_timeframe_override_scope_and_thresholds`）；`volume_profile.touch_bars` 可取 per-tf 覆盖；`fibonacci.basis`/`round.tiers`/pattern thresholds/cross state thresholds 可配置（`test_selective_heuristic_knobs`） | OK |
| snapshot/CLI 周期 | `--timeframe/--data-root` 经 `add_switch_args`；chart 文件名/标题用 profile interval；`1h_4h` 样例测试通过；旧 raw 源/文本 digest 已删；`obs_chart` 不再 import legacy `chart.py`（本次解耦） | OK |
| 衍生周期假设 | OI/LS/taker/top 的 `long_short_ratio_period` 当前 1h；`positioning` 的 1h/4h/24h delta 是**按 ts 小时回溯**（`_at(series, ts - hours*HOUR)`），不依赖行号/周期；funding 按 8h 实际 cadence；`derived_lookbacks` 只影响 legacy window hash 窗口；1h_4h 合成根通过 | OK（若未来改 derived 周期，只需保持 ts 对齐；不改 observation key 公式） |
| 周期边界/未来函数 | `window_at`/`grid_ts` macro cutoff 同公式；no-lookahead 截断抽查通过（旧根）；`macro>=micro` 校验补上；`prior_day`/cross 均 ≤ts | OK |
| 数据根隔离 | manifest 校验 profile/timeframes/grid；换 profile 需独立 root；`default_data_root`/shadow_root 规则；`data_qa`/inventory 按 root | OK |

## 3. 本次 review 发现并修复/清理

1. **profile：macro < micro 未校验** → 新增 `validate_timeframe_pair`，`_load_profile` 拒绝（防 `window_at` macro cutoff 含未来 bar）；测试补充。
2. **cross 配置两处（`system.data.cross_assets` 与 `observation.cross.assets`）可能不一致** → `config_validate` 校验 obs assets 已注册且 ⊆ system 声明；当前配置 0 err/0 warn。
3. **cross 关闭仍读 peer/纳入 key** → `_peer_data` 在 `cross.enabled=false` 时直接 `{}, {}`；`build_cross` disabled 返回补 `peers: []`；测试断言关闭后改 peer 不影响 key、cross_asset.enabled=false。
4. **obs_chart 依赖 legacy `chart.load_visual_config`** → 新增本地 `_load_visual_config` 只读 `config/visual.yaml`，旧 `chart.py` 将来可独立退役；颜色渲染不变。
5. **`stages/history` 死代码/未用 import**（`_apply_cli_env`、`os`/`ENV_*`）删除；`data_qa`/各 observation 模块/obs_chart/`scripts/data_inventory.py` 的 unused import/local 清理（pyflakes clean）。
6. **`DERIVED_KINDS` 三处重复** → `stages/observation.py`、`scripts/data_inventory.py` 统一引用 `store.history.DERIVED_KINDS`。
7. **`ensure_history` macro 缺省 interval fallback 写错为 `15m`** → 修正为 `1h`（仅 fallback；正常 profile 显式配置）。
8. `render_observation_chart` 去掉未使用的 `cfg` 参数；`snapshot`/tests 调用同步；`data_inventory` 去掉未使用的 `_walk` 等。
9. 新增 **1h_4h 合成根 e2e 测试**（大/小周期 + observation + chart）与 profile 非法周期校验测试；其余 402 tests 保持通过。

## 4. 已确认的“设计内保留”（不是 bug / 不在本轮清理）

- 启发式规则（BOS/CHoCH 上下文、Fib auto、zone 语义、level 合并等）默认值保留；是否有用待 Step3/full flow 反馈再调（可通过已配置旋钮/按需扩映射）。
- 部分算法性启发式/常量仍在代码（有意，避免配置爆炸）。
- 批量并行用 POSIX fork 进程池；小批量/非 POSIX 自动退回单进程（功能正确，只是慢）；失败 ts 计数不自动 retry（重跑会复用已建）。
- 旧 `feature`/`read`/`decision`/`distill`/legacy `chart.py` 仍存在（Step3 未设计，不能删）；旧 `backtest/` 仍为 reference。
- 外部 TradingView 逐位 golden 未做（一次性校准已用独立参考公式+no-lookahead+24ts 抽样；可选轻量视觉抽查留到新根/Step3）。

## 5. 冻结前验证（本轮 review 后）

- `python3 -m pytest tests/ -q -p no:cacheprovider` → **404 passed**（已跑；本次新增 2 个：profile 非法周期、1h_4h e2e）。
- `python3 scripts/config_validate.py` → **0 err / 0 warn**（4 profiles + cross assets 交叉检查）。
- `python3 -m src.pipeline.profile validate <id>`（15m_1h / 15m_1h_v2 / 1h_4h / 1h_4h_v2 四个）→ 全部 OK。
- `DATA_ROOT=backtest python3 -m src.stages.observation BTC --ts 1796052600000 --no-write` / `scripts/snapshot.py`（metadata + `--png --preset volatility`）→ smoke OK；samples 6 图仍由最新 obs_chart 生成。
- `scripts/data_inventory.py --root backtest` → 正常（Step2 33.7/36.1KB；投影 46.6/50.0MB；数据指标叶子 1,539/1,685）。
- 1h_4h 合成根 e2e → 240/210 bars、1h/4h observation + structure PNG 通过；`macro<micro` 拒绝。

## 6. 冻结规则（FROZEN policy）

- 冻结后**不改**：Step1 raw 布局/字段/append-only/manifest 契约；Step2 Observation v1 schema/字段语义/key 公式（`klines_hash + derived_hash + extra_hash(full derived+peer) + obs_version`）/config 默认值；snapshot metadata 字段/presets/obs_chart 视觉语义；上述范围内的默认行为。
- **允许（不需解冻）**：按 `post-finalize-todo.md` 重拉新 raw（同契约）；Step3 消费 observation/snapshot（只读）；运营性脚本/文档修正；新增不改变 v1 的测试/样例。
- **需要显式解冻 + 版本/迁移**：改 observation schema/字段语义 → `observation/v2`；改 key 公式/配置默认值 → 说明并重生成；改 Step1 raw 契约 → 新 dataset version；动 legacy 清理按 `future-cleanup.md` 单独评审（不改变 Step1/2 冻结契约）。
- 下一步：**Step3 设计**（等用户思考）；之后 full flow finalize → 新根重拉 → 全量 observation → 归档 → legacy 清理。

## 7. 未来清理

见 **[future-cleanup.md](future-cleanup.md)**（旧 flow/旧根/兼容 shim/旧脚本/样本等；含触发条件与“不要删”清单）。

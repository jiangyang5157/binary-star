# Post-Finalize TODO（全 flow finalize 之后执行）

> 记录 2026-12-18 与用户确认的决定：**旧数据在 finalize 后删除并重新拉取；归档脚本以后再写；前向采集以后再说。** 这些不是当前 pending action，而是下一阶段（新架构全 flow 重跑前）的 checklist。

## 相关

- Step1/Step2 最终冻结记录：`step1-step2-final-review.md`；**未来清理清单（含触发条件/不要删）**：`future-cleanup.md`。

## 已确认的决定

1. **旧数据 → finalize 后删除 + 重新拉最新 raw**
   - `backtest/`（58MB：raw + feature/read/decision/audit）是 legacy 快照；旧 reads/decisions/audits 与新架构不兼容，不会复用。
   - 现在不删（还要做 flow review/交叉检查）；等全 flow 审核 finalized 后统一删。
   - 保留 `docs/notes/` 报告、`docs/notes/data-v1-manifest.json` 作为历史记录（标注 superseded）；旧 raw 本体无需保留（用户已确认过期）。
2. **归档脚本（deferred）**
   - 计划：`scripts/archive_raw.py --root <root> --out <archive.tar.zst>` → 打包 `<root>/<SYM>/history/` + `data-v1`-style manifest（每文件 sha256）+ 归档自身 sha256；可随时手动跑，不是定时任务。
   - 等 finalize 后重新拉完最新 raw、再对新 raw 执行归档；归档放仓库外持久位置并记录路径/hash。
3. **新数据根命名**
   - 不再复用 `backtest/`（名字是历史误名，且新根装全链路产物）；建议新根 **`data/`**（与 `config/system.yaml data.root` 默认一致；如需独立可 `data-v1/`）。
   - 环境变量/CLI 已改用中性名（见下）；旧名仅兼容。
4. **前向采集 / 长历史自动化**：以后再说（若解冻做连续研究再建定时采集；OI/LS/taker/top LS REST 仅 ~30d，更长走 Vision archive）。

## Finalize 后 checklist

- [ ] 1. 全 flow 审核 finalized（Step 1–N 契约冻结；profile/strategy/read/decision/audit/evolution/UI/CLI 无待改项）。
- [ ] 2. 标旧数据为 superseded：`backtest/`、`/tmp/bs_*`（含 `/tmp/bs_single_baseline`、`/tmp/bs_15m_1h_v2`、`/tmp/bs_1h_4h_v2` 等 shadows）；确认没有测试/脚本依赖真实 `backtest/`（测试主要用 mock/tmp）。
- [ ] 3. 删除旧数据根与 shadows；旧 `data-v1-manifest.json` 保留为历史（注明 raw 已退役）。
- [ ] 4. 用新架构重新拉 raw（新根 `data/`，`TIMEFRAME_PROFILE`/`DATA_ROOT`）：
  - `python3 -m src.stages.history BTC XAUT --data-root data --days …`（klines：warmup + 目标窗口；如 45–60d）；
  - OI / LS / taker LS / top LS：REST 只能拿最近 ~30d；funding 按 symbol 节奏；liquidations 无公开源（`false` + 注释，按缺失）；
  - 更长 OI/LS/funding/klines：`scripts/backfill_archive.py --timeframe <profile> --fresh …`（Vision 归档；taker/top LS 不在归档内→只有新抓的 30d 有）。
- [ ] 5. 跑 `scripts/freeze_raw_data.py --root data --out docs/notes/data-vN-manifest.json`；确认 `ok=true`；查看 `profile status`。
- [ ] 6. 跑新架构全 flow（**Observation v1 → Step3 新 read/decision** → audit → 策略/进化按 finalize 结果）；旧 `feature`/`read` 仅 legacy；新 key/version 下重建 baseline/shadow（若需要）；数据清单 `scripts/data_inventory.py` 更新。
- [ ] 7. 写 `scripts/archive_raw.py` 并归档最新 raw + manifest（仓库外持久位置；记录 sha256）。
- [ ] 8. 更新 `README`/`platform-freeze`/`long-term-memory`/`architecture` 与旧文档引用；全量 tests + `config_validate` + 新根 QA。
- [ ] 9. 可选：旧 `labs/`/v2 profile 去留按 finalize 结论清理；新数据根是否纳入定时前向采集再定。

## 命名变更（本轮已落地）

| 概念 | 新名（推荐） | 旧名兼容（deprecated） |
|---|---|---|
| Timeframe Profile env | `TIMEFRAME_PROFILE` | `BINARY_STAR_PROFILE` |
| 数据根 env | `DATA_ROOT` | `BINARY_STAR_DATA_ROOT` |
| stage CLI | `--timeframe`（别名 `--profile`）+ `--data-root` | `--profile` |
| 新数据根目录 | `data/` | `backtest/`（退役） |

- 优先级：新 env > 旧 env > config；旧 env 仍读（fallback），旧 `--profile` 仍可用；所有 stage/CLI（history/feature/read/decision/run/audit/patch/loop/dashboard）统一支持 `--timeframe`/`--data-root`；profile 相关脚本 `--timeframe` 别名已加。
- repo/package 名 `binary-star` 暂不改（旧名不影响运行时）。
- `profile use --print-env` 现在打印 `export TIMEFRAME_PROFILE=...; export DATA_ROOT=...`；`profile status` 显示来源（`env TIMEFRAME_PROFILE` / legacy alias / system.yaml / default）。

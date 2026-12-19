# 历史数据归档可行性验证（Binance Vision）— 2026-12-16

> 只读/下载到 /tmp 缓存；**未改主数据根、未写 read/decision/audit、未调用 LLM**。对应 `scripts/backfill_archive.py` 与 `docs/notes/plan-data-extension.md` 的方案 C。

## 结论：**可**（方案 C 可行）— 60–90 天回填不再卡在 OI/LS 30 天限制

Binance Vision 公开归档（`data.binance.vision/data/futures/um/`）提供：
- `daily/metrics/<SYM>/<SYM>-metrics-YYYY-MM-DD.zip`：5m 粒度，字段含 `sum_open_interest`、`count_long_short_ratio` 等；
- `monthly/fundingRate/<SYM>/<SYM>-fundingRate-YYYY-MM.zip`：`calc_time`、`last_funding_rate`；
- `daily/klines/<SYM>/<iv>/<SYM>-<iv>-YYYY-MM-DD.zip`：15m / 1h。
- 已验证可用日期：至少到 2026-09-20（metrics/klines）；funding 月归档 2026-09/10/11 可用。

## 映射 & 校验（与现有 API 数据对比）

| 数据 | 归档字段 | 现有 derived | 对比（BTC/XAUT 2026-11-20 24h） |
|---|---|---|---|
| OI | `sum_open_interest`（小时整点行） | `open_interest`（`sumOpenInterest`） | **24/24 完全一致**（0.0%） |
| LS | `count_long_short_ratio`（小时整点行） | `long_short_ratio`（`long_short_account_ratio` 的 `longShortRatio`） | 中位 0.018%/0.008%，最大 0.028%/0.020%（API 4 位小数舍入） |
| funding | `last_funding_rate`（`calc_time`） | `funding_rate`（`fundingTime`） | 87/90 点匹配，最大 \|diff\|=0（时间偏移 ≤2s） |

- 回填 60d 时 overlap 校验（49 个已存在小时点）：BTC OI max 0.226%、LS max 1.846%；XAUT OI max 0.612%、LS max 0.025% —— 仅在已有段边界/少数点有舍入级差异；**只追加比现有最早行更早的行，不覆盖现有行**，所以现有 ts 的窗口/特征/read key 不变（已用 `window_at` 指纹验证：追加前后 `ddd27dded391` 不变）。
- `liquidations` 不回填（当前为空；若补会改变现有窗口 → 影响全部旧 read；保持空以保证 key 稳定）。

## 回填脚本 `scripts/backfill_archive.py`

- `--total-days 60|90` = **首个目标 decision 起 60/90 天**；raw 额外提前 16 天（macro 需 336 根=14d 前导 + 余量；micro 240=2.5d；OI 2h；funding 8h）；
- 默认 dry-run（只下载/校验/报告）；`--apply` 会先备份（`/tmp/bak_<SYM>_*`），按 ts 排序追加，并校验**现有 ts 的 window 指纹不变**（变了就报错、提示恢复备份）；
- 只追加更早行：拒绝任何 ≥ 现有最早的插入/覆盖；
- 不写 read/decision/audit；不调用 LLM。

### shadow 实测（BTCUSDT, 60d；`/tmp/bs_shadow` 副本，非主数据根）
- 回填：micro +3132、macro +783、OI +736、LS +736、funding +51；现有 window 指纹不变；
- 旧 ts（10-16 08:00 起）`window_at` 均完整（240 micro/336 macro/2 OI/1 LS/1 funding）；`feature_key_at` 可算；
- 说明：`feature --all` 默认 step 受 manifest 影响（shadow 需带 `manifest.json` 或显式 `--step 2`）；主根 manifest `default_grid_step=2`（30m）。
- XAUT dry-run（60d）：raw +3132/+783、OI +736、LS +736、funding +186；overlap 校验正常。

## 对数据扩展方案的影响（更新建议）

- **方案 C（历史 OI/LS 源）已验证可行** → 不再需要「前向等 1 个月」或「B 回填+放宽旧 ts 派生（distill_version 全读）」。
- 现在最快的干净路径：**归档回填 60/90d（0 LLM）→ 只读新增旧 ts（LLM 或 rule-read）**：
  - 旧 29.4 天 read/feature/decision/audit **全部保留复用**；
  - 新增旧 ts 数：60d ≈ 1470/symbol（→ 两 symbol ~2940 reads ≈ **$5.6** / ~6.5h 串行）；90d ≈ 2910/symbol（~5820 reads ≈ **$11.1** / ~12.9h）；
  - 也可 **0-LLM rule-read** 直接评估 60/90d（`scripts/eval_rule_backfill.py`；正在 shadow 60d 上做）。
- 仍需你拍板：是否 **apply 到主数据根**（append-only，可回滚备份）+ 是否为新增旧 ts 批 LLM 预算（60d ~$5.6 / 90d ~$11.1；或先 0-LLM rule-read 看完再定）。
- 注意：归档只覆盖到 `latest decision`（12-15 08:00）；**12-15 之后的新天**仍需等/每日前向采集；若想同时补到「今天」，需另拉 12-15→now 的 klines/derived（API 可，0 LLM；注意不要改动现有 ts 的 derived 行）。

## 60d shadow 的 0-LLM rule-read 结果（2026-12-16；重要）

在 `/tmp/bs_shadow`（BTCUSDT 60d：10-16→12-15；2881 个 30m ts；归档回填 + feature 0 LLM）上跑 `scripts/eval_rule_backfill.py`（rule_momentum read；8 个 exit/risk 候选；[validation-rule-60d-shadow.md](validation-rule-60d-shadow.md)）：

- **无候选过 v2 门禁**；base accepted **−29.80R**（test −10.57；4 周窗 [−8.56,−6.51,−7.29,−7.45]；6 折全负；bootstrap P=0.0）。
- 最好的 `rule:r2.0_loose2`：accepted **−9.30R**、test **+3.53**、4 周窗 [−5.66,−5.63,−3.43,**+5.42**]、6 折 [−4.20,−4.57,−2.52,−0.25,+1.75,+0.49]、bootstrap CI [−23.85,+5.85]、P=0.108；**前两个 4 周窗与前半段大幅为负，仅最近一段（W3/W4）转正** → 28d 窗口里「接近门禁」主要是**近期 regime 段**贡献；扩到 60d 后整体仍负、folds 不过。
- `rule:r1.75_loose2_nopartial` 类似（accepted −12.36/test +3.25/4w [−7.1,−7.07,−3.3,+5.12]）。
- 结论：**在当前策略/exit 结构 + rule-read 下，样本翻倍到 60d 仍无稳健正期望**；参数/exit 微调不是解；应转向**策略逻辑/特征/周期/数据源**（或停）。**不建议现在花 $5.6 把 60d 旧 ts 再 LLM 读一遍**（P0-3 已示 LLM read 对 BTC 无稳定增量；若坚持验证，作为单次预算项再批）。
- 同时证明：**归档回填 → feature → 0-LLM rule-read 评估** 全链路可行（BTC 60d 约 2–3 分钟本地计算；无 LLM）；可继续在 shadow 上做 0-LLM 结构实验，不必先动主数据根。

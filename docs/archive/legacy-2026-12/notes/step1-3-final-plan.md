# Step1–3 最终运行计划（2026-12-19；Step4 暂停）

> 目标：**Step3 稳定高质量**（先 standalone 评测；通过后再谈 Step4）。Step1/2 0 LLM；Step3 LLM。
> 新根 `data/`；旧 `backtest/` 保留 reference（验收前不删）。

## 0. 冻结范围 / 结构微调（只做必要的）

- **不改 Step1/2/3 契约**：15m_1h profile、Observation v1、observation_read v1.1（read_version=2）、schema/prompt/grounding/key/retry 全部不变；不修改 Step4。
- 唯一运行前修补（非契约）：`scripts/backfill_archive.py --fresh` 允许 **legacy 15m_1h** 的空新根（只影响归档下载/写入；append-only 旧路径不变）。
- 新增评测工具：`scripts/eval_step3_standalone.py`（0 LLM 评估器）；预注册 ts list 文件；证据/report 文档。
- **不做**：Step3 prompt/schema 预调、compact projection/candidate gating、Step4 任何新工作、旧根删除。
- 若 Step3 v1.1 出现系统性问题：**一次性汇总修复 → bump v1.2 → 同一预注册 120 样本全部重读**（最多一轮；不逐项打补丁；不混用 v1.1/v1.2）。

## 1. Step1 新根（0 LLM）

- root `data/`；profile `15m_1h`；symbols **BTCUSDT + XAUTUSDT**；目标 **~180d**（to=2026-12-18T00:00Z；target_start≈2026-06-21；raw warmup 由 fresh 自动留）。
- 主数据：`backfill_archive.py --fresh --profile 15m_1h --total-days 180 --to 2026-12-18T00:00:00Z --apply` → Vision 的 klines（15m/1h）、OI、LS、funding。
- 最新窗口：`history --data-root data --days 30` → REST 补 **taker/top LS**（仅近 ~29.4d；archive 不含）与最近缺口；其余已有则跳过。
- 旧段 taker/top LS 缺失 → Step2 quality warning（不阻塞）；liquidations 无。
- QA：`freeze_raw_data`/manifest/覆盖与 overlap；旧根不动。Step2 前确认 `data/` QA ok。

## 2. Step2 全量 Observation（0 LLM）

- `observation BTC XAUT --all --workers 4`；15m_1h；预计 ~16k obs（2 sym × ~8k ts）、~600–700MB、~7–10min。
- 检查：manifest/QA；新字段；cross_asset；旧段 warning；抽样与旧根结构对照（key/profile 不同是预期）。
- **Step2 冻结**；数据稳定后再生成 read（后续仅追加更晚数据，不回填旧历史）。

## 3. Step3 standalone 评测（LLM；预注册 120 reads）

- **样本**：`BTC + XAUT` 各 **60**；时间铺满 180d（6 个时间层 × 每 symbol 10）；预注册 list（随机种子固定；不对 read 结果挑选）；不按 Step4 候选挑。
  - 参照系：pre-read 的 Observation；forward returns 从 Step2 对应 raw/micro bars 取。
- **评测**：
  1. 稳定性/成本：schema/grounding pass、attempts/重试、失败率、usage、latency。
  2. 方向/校准：`micro`→4 micro bars；`macro/both`→4 macro bars；secondary 8 bars；hit rate vs always-long/majority；confidence 分桶；按 symbol/regime；neutral 占比。
  3. 语义事实：自动数字/年龄/路径核对 + **抽查 24–30 条** summary 事实（人工/规则）。
  4. 预注册写死：4-bar primary，8-bar secondary；不看 read 结果挑样本；不宣称 edge。
- **预算**：120 × ~30k（含重试）≈ **3.5–4.5M tokens**（≈¥10–60；上限 ¥100）；若全量重跑 v1.2 再加 ≈同额；**总预算上限 ¥200**，不超。
- **验收 gate**（先定）：
  - grounding/schema：成功 read 100%（validator 保证）；失败率低、重试可接受；
  - 事实抽查无系统性/高严重度假造；
  - 方向/校准不反向/不显著差于 base（n=120 只作 coarse evidence，不作 edge 结论）；
  - 成本/稳定性可接受。
  - 通过 → 报告 + Step3 stable；不通过 → 一次性修复 v1.2 → 同一 120 样本重读 → 再看 gate；仍失败则停、报告问题，不继续烧。
- **增量扩展**：以后加 reads 复用已有 artifact（同 root、同 Step1/2、同 v1.1）；扩到 240–300 只新增 ts，不重跑旧 120。
- **旧根删除**：本轮**不删 `backtest/`**（对照/失败回退用）；Step3 验收 + 报告通过后标记 superseded，可删除；不早于验收。

## 4. 测试 / 报告 / commit

- 全量 `pytest`（当前 416；新增 eval/selection 测试）；`config_validate`；archive patch 测试/dry-run；新根 QA。
- 报告 `docs/notes/step1-3-final-report.md`：数据覆盖/QA、obs 数、120 reads 结果（方向/校准/事实/成本/重试）、gate 结论、问题与修复（若有）、旧根删除建议、下一步。
- 计划/脚本/报告 commit；旧根不改。

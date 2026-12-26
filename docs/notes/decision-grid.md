# Decision grid / micro × N（2026-12-26 Synced）

> **Current (2026-12-26)**: canonical root = `data/live_fut_15m/`, active profile = `15m_1h_m15` (micro = `15m`, macro = `1h`, 5 symbols: `BTCUSDT`, `ETHUSDT`, `SOLUSDT`, `XAUTUSDT`, `ZECUSDT`).
> Under the Pure-LLM architecture, **strategy evaluation** runs on the `1h` macro-bar cadence (profile-driven Light Gate + macro-bar cooldown: `4×macro` after ORDER, `2×macro` after HOLD with breakout/volume_surge bypass), while **execution & One-Shot ExitPolicy** run on the non-blocking **15-second fast heartbeat** (`15m` closed bars for Paper Live / offline audits). Legacy Step4 Python rules were retired on 2026-12-26; the sections below are preserved as historical 30m→15m migration records.

## 现状（不能静默改）

- `15m_1h` profile：micro=15m、macro=1h、`decision_interval_minutes=30` → **2 × micro**（`grid_step=2`）；这是 BTC/XAUT v1 research/backtest 的 grid。
- canonical `data/` 的 observation/decision/outcome audit 都建立在 **30m grid** 上（34,654 BTC obs / 12,161 XAUT obs 是 15m bars 的一半）。
- raw history 是 15m bars（69k BTC bars）；15m grid 不需要新 raw，需要**新建 15m observations**；当前没有。
- 如果把 live 直接改成 15m 并写入 canonical 30m root：`list_artifacts`/`--all`/performance 会把 30m 和 15m decision 混在一起 → **不可接受**。

## 决策：micro × N 可配置，但 grid 必须隔离

1. **baseline 保持**：`data/` + `15m_1h` 继续是 30m（N=2）；v1 既有 audit/performance 不变。
2. **15m research grid**：新增独立 profile/root，例如 `15m_1h_m15`（micro=15m, macro=1h, decision_interval=15），或等价 grid 命名；用新 root（如 `data_m15`；raw 可复制/硬链 / 共享只读 canonical raw，但 observation/decision/audit 独立目录）。**不把 15m artifacts 写进 canonical 30m root**。
3. **live**：live loop 的 `decision_micro_bars` 必须与它的 data root/profile 一致；30m baseline live 用 N=2；15m live 只能跑经过验证的 15m grid/root。live 的 execution ledger/actual audit 独立（basis=executed_order）；research 的 selected audit（basis=selected_decision）不与之混算。
4. **不能混合评估**：30m 与 15m decisions/outcomes 不在同一个 `--all`/performance 里；可并排对比（两套报告），不能合并成一个 dataset。raw bars 可以共享；观察/决策/审计按 grid 分开。
5. **15m 1×micro 可行**：每根 15m 收盘后决策 → 下一根 15m open 成交（t1）；`decision_ts` = bar open；live loop 只处理 closed bar。技术可行 ≠ 策略更好；必须重新验证。

## 15m v1 重新验证清单（先 research，后 live）

- 在独立 15m root 建 15m observations（same profile windows/params，only grid N=1）。
- 15m `strategy_decision` + `portfolio_outcome_audit`（selected counterfactual）+ performance：n、netR、PF、worst、maxDD、fee drag、TP/SL/timeout 分布、旧/新 split、XAUT short-only 样本。
- 与 30m baseline 对比：**更多决策/入场/换手 → fee 与 worst 是否恶化**；检查是否有重复/相关入场；XAUT 只有 9 个月下行样本，15m 增加样本但仍同 regime。
- 若 15m 更差/不稳定：live 保持 30m；若 15m 明显更好且稳健：形成新 release/grid 记录后再让 live 用 N=1。
- 未完成上述验证前：live 默认 **30m（当前 profile）**；`decision_micro_bars` 可配置但仍隔离。

## 实现接入点（待做）

- `profile`/live loop：`decision_micro_bars`（默认 `decision_interval_minutes / micro`）；校验 `micro × N == decision_interval`；不要 hardcode 30m。
- `data`/artifact 目录按 grid/profile 隔离（新 root 或 grid namespace）；manifest 绑定 profile/grid；`strategy_decision`/audit 的 key 可继续按 observation key；但列表/评估必须只读同一 grid。
- live loop A 的 decision interval 从该 profile 读取；15m live 仅在 15m root/grid 验证通过后启用。


## Pilot 结果（2026-12-19）

- 30d pilot（2026-11-19→12-19）：`data/live_fut_15m` / profile `15m_1h_m15`；30m baseline `data` 同窗口。
- BTC：n 2→4，netR +0.774→+1.558，avgR +0.387→+0.389，PF 1.70→1.71，maxDD −1.11→−2.20；XAUT：n 13→25，netR +3.788→+7.033，avgR +0.291→+0.281，PF 1.45→1.45，maxDD −5.73→−10.18，fee/gross 43% 持平。
- 15m ≈ 2× 交易/费用/回撤，per-trade edge 基本不变；样本太小（BTC 4 笔/XAUT 25 笔）**不能证明更好**。
- 结论：**live 仍默认 30m**；15m full revalidation（BTC 720d/XAUT 9mo，root ~5–6GB，约 1–2h）未做；pilot gate 后再决定。报告：`research/step4/reports/step4-grid15m-v1-pilot.md`。
- 路径：15m root `data/live_fut_15m/`（gitignored；raw history symlink）；对比 `research/step4/grid15m/pilot_30d_comparison.{json,md}`；脚本 `scripts/step4_grid_compare.py`。
- 不能混合 30m/15m artifacts；raw 可共享；live actual ledger/audit 独立。

## One-position 修正（关键）

- 独立 selected 的 30d 对比里 15m 净R翻倍，但那是**每笔独立 counterfactual**；v1 全量 audit 与 live 是 **one-position/busy**。
- one-position pilot：BTC 30m/15m 均 enter 2/4 → busy 1/3 → accepted closed **1/1**（均 −1.105）；XAUT enter 15/29 → busy 8/22 → accepted closed **6/6**，accepted net **+2.176 / +1.442**，avgR +0.363/+0.240。
- 15m 额外信号主要被 busy 吃掉，没有增加 accepted trades；XAUT accepted net 反而更低。**pilot gate 不支持切 15m**；full revalidation 暂不建议（~1–2h/5–6GB），除非用户坚持做全量排除。
- 文件：`research/step4/grid15m/pilot_30d_one_position.json`；`scripts/step4_grid_compare_one_position.py`；报告 `step4-grid15m-v1-pilot.md`。

## 2026-12-20 — 15m unified（current）

- `config/system.yaml`: `data.root: data/live_fut_15m`, `data.profile: 15m_1h_m15`; **one config for research + live**.
- Live cycle = micro × 1 = **15m**; one-position / owner / OCO / ledger unchanged.
- Old `data/` (30m) deleted; old 30m logs archived `research/step4/archive/logs-30m-20261220/`; raw 15m/1h moved to `data/live_fut_15m/<SYM>/history/`.
- `data/live_fut_15m` current 30d pilot (2026-11-19→12-18); expand to **360d** (BTC) / all available (XAUT) add-only; profile/params/cost frozen inside root.
- 15m prior pilot (30d): independent selected net ~2x, avgR same, fee/maxDD ~2x; one-position accepted unchanged, XAUT lower; not proof 15m better; current live switch is accepted risk + research track; baseline + new strategy research needed.

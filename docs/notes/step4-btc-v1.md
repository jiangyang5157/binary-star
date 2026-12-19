> **Historical 30m research (2026-12-20):** results below are the 30m baseline from old `data/`; canonical is now 15m (`data_15m/`, `15m_1h_m15`). Not current 15m validation.

# Step4-BTC candidate v1 — `ema_adx_band` / `ema_adx_band_btc_v1`

> 状态：**FINAL — Step4-BTC v1 research candidate frozen（2026-12-19）**；不是实盘/forward 验证承诺。
> 冻结内容：`ema_adx_band` / `ema_adx_band_btc_v1` 的参数、main binding、read_mode=none、fixed SL 2.5 ATR / TP 2R、exit_overlay none；之后不再调 BTC 参数。
> 规则模块：`src/pipeline/strategy_decision/ema_trend.py`；release：`config/strategies/ema_adx_band_btc_v1.yaml`；主线 binding：`config/strategy_decision.yaml`。
> 研究档案：`research/step4/`（configs/reports；不删除）；详见 `research/step4/reports/step4-strategy-research-report.md` §6。

## 主线

- **strategy_id**：`ema_adx_band`；**release**：`ema_adx_band_btc_v1`；**BTCUSDT only**。
- **read_mode: none**：不读 Step3；Step3 v1.2 仍 frozen 保留为可选层，release `read_support: [none]`，绑定 required 会校验报错；主线零 LLM。
由独立 XAUT 策略 `ema_macro_trend_xaut_v1` 处理（见 `docs/notes/step4-xaut-v1.md`）；**不得直接复用 BTC 参数**（360d XAUT cap30 −4.900R）。
- 主线 binding 在 `config/strategy_decision.yaml`；参数在 `config/strategies/ema_adx_band_btc_v1.yaml`；研究历史在 `research/step4/`（不参与 workflow）。

## 规则（固定）

- 输入：Step2 Observation（EMA 8/21/55、crosses.8x21、macro alignment、micro ADX、ATR、price.close）；无 VP/levels/fib/round、无 read。
- 方向：micro EMA 8/21 交叉 `state=bull/bear` 且 `bars_ago≤4`。
- 过滤：macro alignment 同向；price 在 EMA55 同侧；**micro ADX ∈ [28,30]**（下界趋势 + 上界 overextended）。
- 入场：market，下一根 micro bar open 成交；**SL/TP 的数值写在 release params（`atr_stop: 2.5`, `target_r: 2.0`），公式写在 `ema_trend.py`**：SL=signal close∓2.5×ATR，TP=signal close±2×risk；OrderIntent 携带固定 `stop_loss/take_profit`，模拟器按这两个价格退出；`risk_pct 0.5%`；无 trailing。
- **exit_overlay / trailing 配置：全局默认 none**（`config/strategy_decision.yaml` 的 `defaults.exit_overlay: {mode: none}`）；**BTCUSDT 不 override** → resolved `{"mode": "none"}`；`ema_adx_band_btc_v1` release 里没有 trailing 字段。trailing 逻辑只在 research simulator / 历史 exit_policy 中；主 stage 目前对 non-none 会明确报错（尚未接执行链）。未来 XAUT 可在自己的 symbol binding 写 `exit_overlay`，但要等执行链支持。
- 单 symbol 一次 1 pending/open；market 无 pending；fill 100%（active）、signal fill 88.2%。

## 720d BTC 结果（audit 口径）

| split | n | win | net R | gross R | fee R | avgWin/avgLoss | payoff | PF | worst | maxDD | TP/SL |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---|
| full | 30 | 63.3% | **+19.629** | +26.440 | 6.810 | 1.71 / −1.16 | 1.47 | 2.53 | −1.34 | −2.49 | 19/11 |
| old (<2025-12-22) | 16 | 68.8% | +13.248 | +16.744 | 3.496 | 1.74 / −1.17 | 1.48 | 3.26 | −1.34 | −2.44 | 11/5 |
| new (≥2025-12-22) | 14 | 57.1% | +6.381 | +9.695 | 3.315 | 1.66 / −1.16 | 1.44 | 1.92 | −1.30 | −2.49 | 8/6 |

- dev +19.147R（28 closed）/ val +0.482R（2 closed；n 太小）；long +15.465R / short +4.165R；trend_up/trend_down 都正；audit 全部 integrity/funnel ✅（`research/step4/reports/step4-audit720-ema-adxcap30.md`）。
- 邻域：ADX cap30/31/32 = +19.63/+21.19/+14.01；age2/3+cap30 = +13.27/+20.31（BTC old/new 均正）；XP 不稳定。

## 数据根（canonical，2026-12-19 收口）

- **`data/` = canonical**：BTC 720d（34,654 obs；2024-12→2026-12）+ XAUT 全部可用（12,161 obs；2026-04→12；XAUT 2026-03-26 上市）；旧 180d 根（含 Step3 119 reads）归档到 `research/step4/data_180/`；`data_360/`、`data_720/` 保留为 research roots。
- 主 workflow 不再需要手工 `DATA_ROOT`；默认 `data.root=data/` 即最终候选验证数据；在 canonical 上复测：BTC full +19.629R / old +13.248 / new +6.381（与 data_720 一致）；XAUT 仍不绑定。
- 注意：`data/` 的 BTC observations 来自 data_720（cross_asset 为空；EMA 候选不用 cross）；XAUT observations 来自 data_360（其 cross 用 BTC 360d）；不影响本策略。

## 限制 / 下一步

- 30 closed、val n=2、仅 BTC、仅 ~2 年；forward/更长期待验证；当前为 candidate v1，不实盘。
- **移动止损 trailing overlay 调研（2026-12-19）**：见 `research/step4/reports/step4-trailing-report.md`。Round1 早激活全部更差；Round2 到 +2R + floor 2R/no TP 全期/新段变好，但 **old 段变差**（gap-through 修正后），不稳健 → **不采用 trailing、不创建 v1.1 主 release；v1 fixed SL/TP 保持**。候选配置留在 research archive。
- XAUT 待 BTC final 后独立研究；Step3 保留但本策略不用。


## Final freeze（2026-12-19）

- **tag**：`step4-btc-v1`；final audit：`research/step4/reports/step4-audit-btc-v1-final.md`（canonical `data/`；n=30，net +19.629R，PF 2.53，worst −1.34，maxDD −2.49，funnel/integrity 全部 ✅）。
- 主线：`config/strategy_decision.yaml` → BTCUSDT → `ema_adx_band` / `ema_adx_band_btc_v1`；XAUT → 独立 `ema_macro_trend_xaut_v1`；`defaults.exit_overlay: {mode:none}`，BTC 无 override；`read_mode:none`（Step3 保留可选）。
- 冻结边界：**research-final**（数据/规则/配置/审计/归档已冻结）；**forward/paper/实盘验证未做**，不宣称 live validated。trailing 调研结论是不采用，保持 fixed SL/TP。
- 下一 track：XAUT 独立研究已完成 candidate v1（`docs/notes/step4-xaut-v1.md`；`ema_macro_trend_xaut_v1`，short-only macro 1h cross + risk filters；research candidate，非 live）。

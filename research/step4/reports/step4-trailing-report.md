# Step4-BTC v1.1 — trailing overlay 调研报告（2026-12-19；0 LLM）

> 结论先行：**本轮没有找到能在 old/new 两半都改善 v1 的 trailing 配置；不建议升 v1.1，保留 `ema_adx_band_btc_v1` 的 fixed SL 2.5 ATR / TP 2R。** trailing 只作为 research overlay 留在 `research/step4/`；主线 binding 未改。0 LLM、无 partial、入场完全冻结。

## 1. 研究协议

- 入场/参数冻结为 `ema_adx_band_btc_v1`（BTC，30 closed；720d canonical `data/`）。
- 只改 exit overlay：BE / ATR trailing / floor / no-TP。全部只用**已收盘 bar**更新，**下一根 bar 生效**（无 intrabar/未来）。
- 每根 bar **stop first**，再 TP；trail/BE/initial SL 成交价=stop∓/±`sl_slippage_buffer`；TP=tp；fee=2×taker×entry；同 v1。
- **gap-through 修正**：若下一根 bar 的 open 已跳过 stop，按 **open∓/±slip** 成交（不再按 stop 价）。v1 baseline 的 30 笔中 gap 为 0，所以 v1 数字不变；trailing 修正前会虚高（例如 +28.2R → 修正后 +23.85R）。
- 选择看 **old/new 双段 + PF/worst/maxDD/集中度**，不只看 full net；同样本不继续无限网格。

## 2. Round 1 — 早激活（BE / trail at +1R / +1.5R）：全部更差

文件：`step4-trailing-round1.md/.json`（10 variants，含 baseline）。

- 最好也只是 `trail_atr2p5_15r_notp`：full +12.126R vs baseline +19.629R；`trail_atr2p0_15r_notp` +14.396R；BE/1R 全部 ≤ +6.7R。
- 原因（MFE 分析）：baseline 19 笔 TP 的 MFE 为 1.98–4.24R；**17/19 在 TP 后 20 根内还有 ≥2R 空间**；但 11 笔 SL 中只有 1 笔 MFE≥1R。早激活把大量本会到 2R 的赢家提前扫出，而救不到 SL。
- 只把激活推到 +2R 并加 floor，才可能保留 2R 赢家并让趋势延伸。

## 3. Round 2 — 到 +2R 才接管：full/new 变好，但 old 变差；**不稳健**

文件：`step4-trailing-round2.md/.json`；baseline `trail_none` 同 v1。

| variant | full | old | new | PF | worst | maxDD | 结论 |
|---|---:|---:|---:|---:|---:|---:|---|
| `trail_none` (v1) | **+19.629** | **+13.248** | +6.381 | 2.53 | −1.34 | −2.49 | 基线 |
| `trail_atr2p0_2r_floor2p0_notp` | +23.852 | 12.788 (−0.46) | +11.064 (+4.68) | 2.86 | −1.34 | −2.49 | old 微负；最接近保留 old |
| `trail_atr2p5_2r_floor1p5_notp` | **+25.545** | 12.119 (−1.13) | **+13.427** (+7.05) | 3.00 | −1.34 | −2.49 | full/new 最高，但 old −1.13 |
| `trail_atr3p0_2r_floor1p5_notp` | +25.465 | 12.630 (−0.62) | +12.835 (+6.45) | 2.99 | −1.34 | −2.49 | 同样 old 负 |
| `trail_atr2p5_2r_floor2p0_notp` | +23.417 | 12.571 (−0.68) | +10.847 (+4.47) | 2.83 | −1.34 | −2.49 | old 负 |
| `trail_atr4p0_2r_floor2p0_notp` | +23.638 | 11.983 (−1.27) | +11.655 (+5.27) | 2.85 | −1.34 | −2.49 | old 负 |
| `trail_atr2p5_15r_floor1p0_notp` | +13.761 | 7.502 (−5.75) | 6.259 (−0.12) | 2.19 | −1.34 | −2.71 | 早激活仍差 |
| `trail_atr3p0_2r_floor2p0_tp` (control) | +19.629 | +13.248 | +6.381 | 2.53 | −1.34 | −2.49 | = baseline（TP 先到，不 trail） |

**为什么不能采用：**
- **old 段（16 笔）全部 trailing 版本都低于 baseline**（−0.46 至 −6）；改善只在 **new 段**；
- 全期 +4–6R 的提升由 **3 笔新段大趋势**主导（`trail_atr2p5_floor1p5`：7 笔改善 / 12 笔变差，top3 贡献超过全部净增量；`atr2.0_floor2.0`：9 改善 / 9 变差）；
- 正确加入 gap-through 后，floor/stop 的乐观成交消失；旧段本可拿到的 2R TP 被 gap/回撤退回；
- 这是 **TP 2R 与让赢家跑的结构性取舍**，不是“再调一个 ATR 数”能解决；在 30 笔上继续找只会过拟合。
- 所有候选均通过 audit 完整性（funnel/逐笔/无未来/价格/R 复算；gap 已按 open 校验）：`step4-audit-trail-atr2p0_2r_floor2p0_notp-full.*`、`step4-audit-trail-atr2p5_2r_floor1p5_notp-{full,old,new}.*`。

## 4. 决定与下一步

- **v1 保持不动**：`ema_adx_band_btc_v1` / fixed SL 2.5 ATR / TP 2R / no trailing；主 binding 仍 v1。
- **不创建 v1.1 主 release**；trailing 配置留在 research archive（`research/step4/configs/ema_adx_band_trailing_round1/2.yaml`）。
- 配置默认：`config/strategy_decision.yaml → defaults.exit_overlay: {mode: none}`；BTCUSDT binding 不 override → resolved none；主 stage 目前对 non-none 报错（未接执行链）；XAUT 未来再议。
- 若未来还要解 old/new 取舍：更合理的是 **partial TP at 2R + trail 剩余仓**（旧段锁 2R，新段留尾部），但 partial 是你之前明确留作未来的功能，本轮未做；需要单独预注册与审计。
- 其他方向：forward 数据验证、XAUT 独立策略；不建议继续在 720d 上扫 trailing 参数。

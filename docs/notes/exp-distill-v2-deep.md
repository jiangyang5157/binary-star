# 蒸馏 v2 深化诊断（0-LLM）：VP 区/置换安慰剂 + derived/flow 条件价值

> 2026-12-17 · `scripts/distill_v2_deep.py`；只读 `/tmp/distill_v2` + raw bars。H=24h；**描述性研究，非策略回测、未扣费**。
> 安慰剂（置换）：取同一数据集同 side 另一个事件的「相对距离 d + 宽度 w」，放到当前价上算守住/方向；其边际几何分布与真实 zone 相同，若真实 zone 位置有 S/R 信息，应显著优于置换。

## 1. VP 支撑/阻力区：分组 + 置换安慰剂对照（24h）

> 事件=最近 support/resistance 且距边界 ≤1.0 ATR。`held_w`=未来 24h 未刺破区间外沿；`pos`=方向为正（support=上涨/resistance=下跌）；安慰剂列=置换几何的同一指标。

### btc_29d（support n=548 / resistance n=741）

| side | 组 | n | held_w% | 置换安慰剂 held_w% | 方向为正% | 方向均收益% |
|---|---|---:|---:|---:|---:|---:|
| support | ALL | 548 | 15.3% | 15.7% | 34.7% | -1.187% |
| support | macro_current | 169 | 28.4% | 20.1% | 39.6% | -0.439% |
| support | micro_current | 379 | 9.5% | 13.7% | 32.5% | -1.521% |
| support | strength_hi | 232 | 21.6% | 19.0% | 40.1% | -1.024% |
| support | strength_lo | 316 | 10.8% | 13.3% | 30.7% | -1.307% |
| support | touched>=1 | 537 | 14.9% | 15.5% | 34.8% | -1.186% |
| support | touched=0 | 11 | 36.4% | 27.3% | 27.3% | -1.264% |
| support | width_hi | 418 | 15.8% | 16.3% | 34.4% | -1.356% |
| support | width_lo | 130 | 13.8% | 13.8% | 35.4% | -0.644% |
| support | half1 | 250 | 11.6% | 15.6% | 32.4% | -0.788% |
| support | half2 | 298 | 18.5% | 15.8% | 36.6% | -1.522% |
| resistance | ALL | 741 | 27.7% | 30.8% | 60.1% | +1.482% |
| resistance | macro_current | 327 | 38.5% | 30.9% | 54.1% | +1.506% |
| resistance | micro_current | 414 | 19.1% | 30.7% | 64.7% | +1.463% |
| resistance | strength_hi | 292 | 32.9% | 33.9% | 60.6% | +2.043% |
| resistance | strength_lo | 449 | 24.3% | 28.7% | 59.7% | +1.117% |
| resistance | touched>=1 | 708 | 28.1% | 30.9% | 59.2% | +1.525% |
| resistance | touched=0 | 33 | 18.2% | 27.3% | 78.8% | +0.568% |
| resistance | width_hi | 553 | 32.0% | 34.0% | 63.7% | +1.822% |
| resistance | width_lo | 188 | 14.9% | 21.3% | 49.5% | +0.482% |
| resistance | half1 | 340 | 25.3% | 32.1% | 56.5% | +0.577% |
| resistance | half2 | 401 | 29.7% | 29.7% | 63.1% | +2.249% |

### xaut_29d（support n=608 / resistance n=555）

| side | 组 | n | held_w% | 置换安慰剂 held_w% | 方向为正% | 方向均收益% |
|---|---|---:|---:|---:|---:|---:|
| support | ALL | 608 | 22.2% | 22.4% | 54.6% | -0.182% |
| support | macro_current | 130 | 17.7% | 19.2% | 61.5% | +0.296% |
| support | macro_prior | 96 | 60.4% | 28.1% | 81.2% | +0.257% |
| support | micro_current | 382 | 14.1% | 22.0% | 45.5% | -0.456% |
| support | strength_hi | 287 | 29.3% | 26.5% | 56.4% | -0.352% |
| support | strength_lo | 321 | 15.9% | 18.7% | 53.0% | -0.030% |
| support | touched>=1 | 571 | 22.6% | 22.2% | 53.6% | -0.228% |
| support | touched=0 | 37 | 16.2% | 24.3% | 70.3% | +0.523% |
| support | width_hi | 524 | 23.1% | 22.1% | 53.4% | -0.291% |
| support | width_lo | 84 | 16.7% | 23.8% | 61.9% | +0.492% |
| support | half1 | 204 | 15.7% | 20.6% | 40.2% | -0.852% |
| support | half2 | 404 | 25.5% | 23.3% | 61.9% | +0.156% |
| resistance | ALL | 555 | 18.7% | 15.9% | 45.9% | +0.002% |
| resistance | macro_current | 118 | 45.8% | 20.3% | 50.0% | +0.007% |
| resistance | macro_prior | 36 | 30.6% | 25.0% | 47.2% | +0.049% |
| resistance | micro_current | 401 | 9.7% | 13.7% | 44.6% | -0.004% |
| resistance | strength_hi | 276 | 23.9% | 14.1% | 44.9% | -0.043% |
| resistance | strength_lo | 279 | 13.6% | 17.6% | 47.0% | +0.046% |
| resistance | touched>=1 | 525 | 18.3% | 13.7% | 44.6% | -0.027% |
| resistance | touched=0 | 30 | 26.7% | 53.3% | 70.0% | +0.496% |
| resistance | width_hi | 502 | 19.3% | 15.5% | 46.6% | -0.002% |
| resistance | width_lo | 53 | 13.2% | 18.9% | 39.6% | +0.033% |
| resistance | half1 | 242 | 24.4% | 19.0% | 52.9% | +0.284% |
| resistance | half2 | 313 | 14.4% | 13.4% | 40.6% | -0.217% |

### btc_60d（support n=1132 / resistance n=1607）

| side | 组 | n | held_w% | 置换安慰剂 held_w% | 方向为正% | 方向均收益% |
|---|---|---:|---:|---:|---:|---:|
| support | ALL | 1132 | 13.5% | 13.4% | 35.2% | -0.996% |
| support | macro_current | 293 | 24.9% | 15.0% | 39.9% | -0.569% |
| support | macro_prior | 34 | 0.0% | 0.0% | 0.0% | -2.152% |
| support | micro_current | 805 | 9.9% | 13.4% | 35.0% | -1.102% |
| support | strength_hi | 457 | 20.4% | 17.7% | 39.2% | -1.015% |
| support | strength_lo | 675 | 8.9% | 10.5% | 32.6% | -0.983% |
| support | touched>=1 | 1115 | 13.4% | 13.4% | 35.4% | -0.993% |
| support | touched=0 | 17 | 23.5% | 17.6% | 23.5% | -1.178% |
| support | width_hi | 874 | 15.3% | 14.6% | 37.3% | -1.003% |
| support | width_lo | 258 | 7.4% | 9.3% | 28.3% | -0.969% |
| support | half1 | 578 | 11.9% | 17.8% | 35.8% | -0.819% |
| support | half2 | 554 | 15.2% | 8.8% | 34.7% | -1.180% |
| resistance | ALL | 1607 | 32.0% | 35.8% | 62.5% | +1.109% |
| resistance | macro_current | 676 | 47.9% | 31.7% | 61.1% | +1.041% |
| resistance | macro_prior | 95 | 62.1% | 83.2% | 92.6% | +2.657% |
| resistance | micro_current | 836 | 15.7% | 33.7% | 60.3% | +0.987% |
| resistance | strength_hi | 683 | 40.6% | 38.2% | 63.5% | +1.432% |
| resistance | strength_lo | 924 | 25.6% | 34.0% | 61.8% | +0.870% |
| resistance | touched>=1 | 1538 | 32.2% | 36.4% | 62.3% | +1.119% |
| resistance | touched=0 | 69 | 27.5% | 21.7% | 68.1% | +0.880% |
| resistance | width_hi | 1162 | 34.9% | 34.9% | 62.8% | +1.293% |
| resistance | width_lo | 445 | 24.3% | 38.2% | 61.8% | +0.627% |
| resistance | half1 | 841 | 35.9% | 41.9% | 64.3% | +0.791% |
| resistance | half2 | 766 | 27.7% | 29.1% | 60.6% | +1.457% |

### btc_180d（support n=549 / resistance n=649）

| side | 组 | n | held_w% | 置换安慰剂 held_w% | 方向为正% | 方向均收益% |
|---|---|---:|---:|---:|---:|---:|
| support | ALL | 549 | 41.7% | 40.8% | 49.5% | -0.145% |
| support | macro_current | 173 | 64.7% | 46.8% | 59.5% | +0.214% |
| support | macro_prior | 92 | 68.5% | 44.6% | 45.7% | -0.160% |
| support | micro_current | 284 | 19.0% | 35.9% | 44.7% | -0.359% |
| support | strength_hi | 226 | 44.2% | 38.1% | 46.0% | -0.248% |
| support | strength_lo | 323 | 39.9% | 42.7% | 52.0% | -0.072% |
| support | touched>=1 | 519 | 39.7% | 39.7% | 47.8% | -0.184% |
| support | touched=0 | 30 | 76.7% | 60.0% | 80.0% | +0.527% |
| support | width_hi | 414 | 41.3% | 38.9% | 47.1% | -0.243% |
| support | width_lo | 135 | 43.0% | 46.7% | 57.0% | +0.157% |
| support | half1 | 306 | 41.8% | 48.4% | 52.9% | +0.051% |
| support | half2 | 243 | 41.6% | 31.3% | 45.3% | -0.392% |
| resistance | ALL | 649 | 42.2% | 39.8% | 47.8% | +0.111% |
| resistance | macro_current | 271 | 54.6% | 37.3% | 46.5% | -0.113% |
| resistance | macro_prior | 84 | 54.8% | 45.2% | 45.2% | +0.070% |
| resistance | micro_current | 294 | 27.2% | 40.5% | 49.7% | +0.329% |
| resistance | strength_hi | 216 | 50.0% | 35.6% | 48.1% | +0.277% |
| resistance | strength_lo | 433 | 38.3% | 41.8% | 47.6% | +0.028% |
| resistance | touched>=1 | 627 | 42.1% | 40.4% | 48.0% | +0.109% |
| resistance | touched=0 | 22 | 45.5% | 22.7% | 40.9% | +0.165% |
| resistance | width_hi | 442 | 47.7% | 37.8% | 51.4% | +0.258% |
| resistance | width_lo | 207 | 30.4% | 44.0% | 40.1% | -0.204% |
| resistance | half1 | 327 | 33.0% | 47.7% | 43.1% | -0.243% |
| resistance | half2 | 322 | 51.6% | 31.7% | 52.5% | +0.470% |

### xaut_180d（support n=502 / resistance n=584）

| side | 组 | n | held_w% | 置换安慰剂 held_w% | 方向为正% | 方向均收益% |
|---|---|---:|---:|---:|---:|---:|
| support | ALL | 502 | 37.6% | 40.8% | 44.2% | -0.065% |
| support | macro_current | 202 | 51.0% | 47.5% | 46.0% | -0.218% |
| support | macro_prior | 37 | 81.1% | 45.9% | 54.1% | +0.671% |
| support | micro_current | 263 | 21.3% | 35.0% | 41.4% | -0.051% |
| support | strength_hi | 205 | 31.7% | 33.2% | 46.3% | +0.079% |
| support | strength_lo | 297 | 41.8% | 46.1% | 42.8% | -0.164% |
| support | touched>=1 | 481 | 38.0% | 41.8% | 45.1% | -0.038% |
| support | touched=0 | 21 | 28.6% | 19.0% | 23.8% | -0.687% |
| support | width_hi | 347 | 33.1% | 35.4% | 44.1% | +0.001% |
| support | width_lo | 155 | 47.7% | 52.9% | 44.5% | -0.211% |
| support | half1 | 264 | 43.2% | 40.5% | 48.9% | +0.011% |
| support | half2 | 238 | 31.5% | 41.2% | 39.1% | -0.149% |
| resistance | ALL | 584 | 45.2% | 47.9% | 51.7% | +0.029% |
| resistance | macro_current | 251 | 69.3% | 48.6% | 59.0% | +0.178% |
| resistance | macro_prior | 45 | 53.3% | 51.1% | 40.0% | -0.120% |
| resistance | micro_current | 288 | 22.9% | 46.9% | 47.2% | -0.078% |
| resistance | strength_hi | 206 | 33.0% | 46.6% | 46.6% | +0.055% |
| resistance | strength_lo | 378 | 51.9% | 48.7% | 54.5% | +0.015% |
| resistance | touched>=1 | 546 | 42.7% | 46.0% | 50.4% | +0.019% |
| resistance | touched=0 | 38 | 81.6% | 76.3% | 71.1% | +0.174% |
| resistance | width_hi | 433 | 41.8% | 44.8% | 46.0% | -0.067% |
| resistance | width_lo | 151 | 55.0% | 57.0% | 68.2% | +0.305% |
| resistance | half1 | 267 | 43.4% | 44.9% | 46.1% | -0.125% |
| resistance | half2 | 317 | 46.7% | 50.5% | 56.5% | +0.159% |

## 2. derived/flow 条件价值（24h；高低分位 = 25% vs 75%）

> 每数据集内按变量分位分高低组，比较未来 24h `|收益|` 与 `方向收益`；`OOS`=前后半段 `high−low |ret|` 同号（且与全段同号）。跨数据集一致性比单数据集显著更重要。

| 变量 | 数据集 | n | high\|ret\|% | low\|ret\|% | high ret% | low ret% | 方向一致(前后半) |
|---|---|---:|---:|---:|---:|---:|---|
| ls_last | btc_29d | 1408 | 5.239% | 2.508% | -3.057% | -1.097% | ✓ |
| oi_delta24 | btc_29d | 1362 | 4.848% | 2.880% | -3.215% | +0.621% | ✓ |
| rv24 | btc_29d | 1408 | 4.932% | 2.408% | -1.860% | -1.078% | ✓ |
| cvd8 | btc_29d | 1408 | 2.592% | 3.322% | -0.988% | -1.744% | × |
| funding_last | btc_29d | 1408 | 3.603% | 2.628% | -1.880% | -0.058% | ✓ |
| large_trade_z | btc_29d | 1408 | 2.987% | 3.248% | -1.175% | -1.236% | × |
| ls_last | xaut_29d | 1409 | 1.402% | 0.967% | -0.753% | +0.395% | ✓ |
| oi_delta24 | xaut_29d | 1363 | 1.227% | 1.035% | -0.548% | -0.432% | ✓ |
| rv24 | xaut_29d | 1409 | 1.432% | 0.734% | -0.573% | +0.104% | ✓ |
| cvd8 | xaut_29d | 1409 | 1.109% | 1.157% | +0.020% | -0.169% | ✓ |
| funding_last | xaut_29d | 1409 | 0.943% | 1.202% | -0.261% | -0.284% | ✓ |
| large_trade_z | xaut_29d | 1409 | 1.249% | 1.002% | -0.163% | -0.128% | ✓ |
| ls_last | btc_60d | 2880 | 3.679% | 1.986% | -2.275% | -0.926% | ✓ |
| oi_delta24 | btc_60d | 2834 | 3.227% | 2.585% | -1.835% | -0.790% | × |
| rv24 | btc_60d | 2880 | 3.664% | 1.196% | -1.137% | -0.334% | ✓ |
| cvd8 | btc_60d | 2880 | 1.857% | 2.240% | -0.744% | -1.097% | ✓ |
| funding_last | btc_60d | 2880 | 1.564% | 2.804% | -0.503% | -1.209% | × |
| large_trade_z | btc_60d | 2880 | 2.317% | 2.327% | -0.947% | -1.023% | × |
| ls_last | btc_180d | 1088 | 2.415% | 1.487% | -0.823% | +0.098% | × |
| oi_delta24 | btc_180d | 1088 | 2.030% | 1.584% | -0.473% | -0.320% | ✓ |
| rv24 | btc_180d | 1088 | 2.404% | 1.189% | -0.352% | +0.275% | ✓ |
| cvd8 | btc_180d | 1088 | 1.639% | 1.525% | +0.144% | -0.162% | × |
| funding_last | btc_180d | 1088 | 1.555% | 1.399% | +0.190% | -0.320% | ✓ |
| large_trade_z | btc_180d | 1088 | 1.625% | 1.650% | -0.265% | -0.183% | × |
| ls_last | xaut_180d | 1088 | 1.007% | 0.837% | -0.262% | -0.039% | × |
| oi_delta24 | xaut_180d | 1088 | 0.764% | 0.907% | -0.069% | +0.047% | ✓ |
| rv24 | xaut_180d | 1088 | 1.032% | 0.595% | +0.066% | -0.047% | ✓ |
| cvd8 | xaut_180d | 1088 | 0.950% | 0.735% | +0.081% | -0.129% | ✓ |
| funding_last | xaut_180d | 1088 | 0.778% | 0.865% | -0.145% | -0.097% | ✓ |
| large_trade_z | xaut_180d | 1088 | 0.992% | 0.629% | -0.082% | -0.088% | ✓ |

**跨数据集汇总（high−low |ret| / high−low ret 方向）**

- `ls_last`： btc_29d: Δ|ret|=+2.731pp, Δret=-1.960pp, ✓；xaut_29d: Δ|ret|=+0.435pp, Δret=-1.148pp, ✓；btc_60d: Δ|ret|=+1.693pp, Δret=-1.349pp, ✓；btc_180d: Δ|ret|=+0.928pp, Δret=-0.921pp, ×；xaut_180d: Δ|ret|=+0.170pp, Δret=-0.223pp, ×
- `oi_delta24`： btc_29d: Δ|ret|=+1.968pp, Δret=-3.835pp, ✓；xaut_29d: Δ|ret|=+0.191pp, Δret=-0.116pp, ✓；btc_60d: Δ|ret|=+0.642pp, Δret=-1.045pp, ×；btc_180d: Δ|ret|=+0.447pp, Δret=-0.153pp, ✓；xaut_180d: Δ|ret|=-0.143pp, Δret=-0.116pp, ✓
- `rv24`： btc_29d: Δ|ret|=+2.524pp, Δret=-0.781pp, ✓；xaut_29d: Δ|ret|=+0.699pp, Δret=-0.677pp, ✓；btc_60d: Δ|ret|=+2.468pp, Δret=-0.803pp, ✓；btc_180d: Δ|ret|=+1.215pp, Δret=-0.626pp, ✓；xaut_180d: Δ|ret|=+0.437pp, Δret=+0.113pp, ✓
- `cvd8`： btc_29d: Δ|ret|=-0.729pp, Δret=+0.756pp, ×；xaut_29d: Δ|ret|=-0.048pp, Δret=+0.189pp, ✓；btc_60d: Δ|ret|=-0.382pp, Δret=+0.354pp, ✓；btc_180d: Δ|ret|=+0.114pp, Δret=+0.306pp, ×；xaut_180d: Δ|ret|=+0.215pp, Δret=+0.211pp, ✓
- `funding_last`： btc_29d: Δ|ret|=+0.975pp, Δret=-1.822pp, ✓；xaut_29d: Δ|ret|=-0.258pp, Δret=+0.023pp, ✓；btc_60d: Δ|ret|=-1.240pp, Δret=+0.706pp, ×；btc_180d: Δ|ret|=+0.156pp, Δret=+0.509pp, ✓；xaut_180d: Δ|ret|=-0.086pp, Δret=-0.048pp, ✓
- `large_trade_z`： btc_29d: Δ|ret|=-0.261pp, Δret=+0.061pp, ×；xaut_29d: Δ|ret|=+0.246pp, Δret=-0.035pp, ✓；btc_60d: Δ|ret|=-0.010pp, Δret=+0.076pp, ×；btc_180d: Δ|ret|=-0.025pp, Δret=-0.082pp, ×；xaut_180d: Δ|ret|=+0.363pp, Δret=+0.006pp, ✓

## 结论（0-LLM 深化诊断）

1. **VP 支撑/阻力区 vs 置换安慰剂**：整体上真实 zone 的 24h「未刺破外沿率」与同分布置换水平接近（例：BTC 29d support 15.3% vs 15.7%、resistance 27.7% vs 30.8%；BTC 60d support 13.5% vs 13.4%、resistance 32.0% vs 35.8%）→ **当前窗口 zone 的“位置”本身没有稳定优于随机同分布水平的 S/R 能力**。少数亮点：**macro prior 窗口 support**（XAUT 29d 60.4% vs 28.1%，n=96；BTC 180d 68.5% vs 44.6%，n=92）与 **prior resistance**（BTC 180d 54.8% vs 45.2%，n=84）更好；但 BTC 60d prior resistance 反而更差（62.1% vs 83.2%）→ **prior-window 线索不一致、小样本，不可当信号**。`strength_hi` 在 XAUT 29d resistance（23.9% vs 14.1%）与 BTC 180d support/resistance（44.2/50.0% vs 38.1/35.6%）略好于安慰剂，但非跨数据集一致；`half1/half2` 不稳定。方向收益主要随市场 regime（29d/60d 下跌：resistance 做空 60%+ 正、support 做多 35%），不是 zone alpha。
2. **derived/flow 条件价值**：
   - `rv24`：高 25% 的未来 24h |收益| 在 **5/5 数据集**都高于低 25%（Δ+0.44~+2.52pp），OOS 前后半段 **5/5 同号** → 稳定的**波动聚集/风险**信息（不提供方向）。
   - `ls_last`：高 LS 的未来 |收益| 在 **5/5** 更高（+0.17~+2.73pp），未来收益在 5/5 更低（−0.22~−1.96pp）→ 散户多头极端 = 更高波动 + 偏空，但 180d OOS 半段不稳。
   - `oi_delta24`：高 OI 增量的未来 |收益| 4/5 更高（XAUT 180d 例外 −0.14pp），未来收益多为更低（BTC 29d −3.84pp）；regime 依赖明显。
   - `cvd8`：弱；`funding_last`、`large_trade_z`：跨数据集不一致，价值低。
3. **字段选择建议（供后续 feature v2 / LLM observation / 策略）**：
   - **P0 进蒸馏 v2**：`rv24`（波动/风险）、`ls_last`（波动+反向风险）、`oi_delta24`（波动/regime）；保留为风险/波动语境，不作方向信号。
   - **P1 进 LLM observation（结构化摘要，少量）**：nearest support/resistance + zone 强度/触碰/角色、prior-window zones（标注小样本/未证实）、VP evolution；用于让 LLM 有结构化 S/R 语境、order 层有候选锚点/目标。
   - **P2 只留数据/暂不进 LLM**：完整 zones 列表、funding、large_trade、wick、cvd8（弱或不稳）；liquidations 仍缺。
4. **对 order/LLM 的含义**：zone 不适合做“触碰即交易”信号；可以进 **候选几何/锚点/目标/止损的确定性菜单**（0-LLM 先测可执行性/费用结构），LLM 是否参与以及怎么参与（选方向/模板/候选 ID）仍按测试与策略决定。下一步：zone 锚点几何的 0-LLM 回测 + 选定字段进 feature/observation + LLM raw 可观测性修复。

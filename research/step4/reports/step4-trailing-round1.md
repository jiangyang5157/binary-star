# Step4-BTC v1.1 — trailing overlay research（0 LLM；entry frozen）

> release=`ema_adx_band_btc_v1`; strategy=`ema_adx_band`; symbol=BTCUSDT; root=`/Users/yangjiang/workspace/binary-star/data`; variants=`research/step4/configs/ema_adx_band_trailing_round1.yaml`; elapsed=38.5s.

## 口径（pre-registered）

- 入场/参数完全冻结为 `ema_adx_band_btc_v1`；只改 exit overlay；baseline = fixed SL 2.5 ATR / TP 2R。
- **BE**：MFE≥activation_r 后 stop→entry；**ATR trail**：stop=extreme−/+trail_atr×ATR_entry（只收紧）；keep_tp=true 保留 2R TP；false 去掉 TP。
- 更新只用**已收盘 bar**，下一根才生效（无 intrabar/未来）；每根 bar **stop first**，再 TP；SL/trail 成交=stop∓/±sl_buffer；TP=tp；fee=2×taker×entry。
- 单 symbol 单仓位；exit 改变可能改变后续 busy/可交易信号（path effect）；不重调任何入场参数。

## 1. Full 720d comparison（baseline 在前）

| variant | n | win | net R | Δnet vs base | gross R | fee R | avg R | avgWin | avgLoss | payoff | PF | worst | maxDD | TP/SL/trail | fill/sig | checks |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---|
| trail_none | 30 | 63.3% | 19.629 | +0.000 | 26.440 | 6.810 | 0.654 | 1.707 | -1.164 | 1.467 | 2.533 | -1.342 | -2.490 | 19/11/0 | 0.88 | ✅ |
| trail_be_1r | 30 | 36.7% | 4.740 | -14.889 | 11.551 | 6.810 | 0.158 | 1.729 | -0.752 | 2.301 | 1.332 | -1.342 | -3.172 | 11/10/9 | 0.88 | ✅ |
| trail_atr2p5_1r_tp | 30 | 53.3% | 4.761 | -14.868 | 11.572 | 6.810 | 0.159 | 1.052 | -0.862 | 1.220 | 1.394 | -1.342 | -3.057 | 8/10/12 | 0.88 | ✅ |
| trail_atr2p0_1r_tp | 30 | 66.7% | 4.136 | -15.493 | 10.946 | 6.810 | 0.138 | 0.787 | -1.160 | 0.678 | 1.356 | -1.342 | -3.557 | 7/10/13 | 0.88 | ✅ |
| trail_atr1p5_1r_tp | 30 | 66.7% | 3.296 | -16.333 | 10.106 | 6.810 | 0.110 | 0.745 | -1.160 | 0.642 | 1.284 | -1.342 | -3.360 | 4/10/16 | 0.88 | ✅ |
| trail_atr1p5_1r_notp | 30 | 66.7% | 4.867 | -14.763 | 11.677 | 6.810 | 0.162 | 0.823 | -1.160 | 0.710 | 1.419 | -1.342 | -3.360 | 0/10/20 | 0.88 | ✅ |
| trail_atr2p0_1r_notp | 30 | 66.7% | 3.790 | -15.839 | 10.601 | 6.810 | 0.126 | 0.770 | -1.160 | 0.663 | 1.327 | -1.342 | -3.557 | 0/10/20 | 0.88 | ✅ |
| trail_atr2p5_1r_notp | 30 | 53.3% | 6.729 | -12.900 | 13.540 | 6.810 | 0.224 | 1.175 | -0.862 | 1.363 | 1.557 | -1.342 | -3.057 | 0/10/20 | 0.88 | ✅ |
| trail_atr2p0_15r_notp | 30 | 66.7% | 14.396 | -5.233 | 21.207 | 6.810 | 0.480 | 1.300 | -1.160 | 1.120 | 2.241 | -1.342 | -2.754 | 0/10/20 | 0.88 | ✅ |
| trail_atr2p5_15r_notp | 30 | 66.7% | 12.126 | -7.503 | 18.936 | 6.810 | 0.404 | 1.186 | -1.160 | 1.023 | 2.045 | -1.342 | -2.953 | 0/10/20 | 0.88 | ✅ |

## 2. old / new（时间两半）

| variant | split | n | win | net R | Δnet vs base | PF | worst | maxDD | TP/SL/trail |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| trail_none | old | 16 | 68.8% | 13.248 | +0.000 | 3.259 | -1.342 | -2.443 | 11/5/0 |
| trail_none | new | 14 | 57.1% | 6.381 | +0.000 | 1.920 | -1.299 | -2.490 | 8/6/0 |
| trail_be_1r | old | 16 | 37.5% | 4.305 | -8.943 | 1.675 | -1.342 | -3.172 | 6/4/6 |
| trail_be_1r | new | 14 | 35.7% | 0.435 | -5.946 | 1.055 | -1.299 | -2.571 | 5/6/3 |
| trail_atr2p5_1r_tp | old | 16 | 56.2% | 5.765 | -7.484 | 2.167 | -1.342 | -3.057 | 5/4/7 |
| trail_atr2p5_1r_tp | new | 14 | 50.0% | -1.003 | -7.384 | 0.859 | -1.299 | -2.490 | 3/6/5 |
| trail_atr2p0_1r_tp | old | 16 | 75.0% | 6.534 | -6.714 | 2.401 | -1.342 | -2.754 | 5/4/7 |
| trail_atr2p0_1r_tp | new | 14 | 57.1% | -2.398 | -8.779 | 0.654 | -1.299 | -3.557 | 2/6/6 |
| trail_atr1p5_1r_tp | old | 16 | 75.0% | 4.878 | -8.370 | 2.046 | -1.342 | -2.556 | 2/4/10 |
| trail_atr1p5_1r_tp | new | 14 | 57.1% | -1.582 | -7.963 | 0.772 | -1.299 | -3.360 | 2/6/6 |
| trail_atr1p5_1r_notp | old | 16 | 75.0% | 3.972 | -9.277 | 1.851 | -1.342 | -2.556 | 0/4/12 |
| trail_atr1p5_1r_notp | new | 14 | 57.1% | 0.895 | -5.486 | 1.129 | -1.299 | -3.360 | 0/6/8 |
| trail_atr2p0_1r_notp | old | 16 | 75.0% | 3.907 | -9.342 | 1.837 | -1.342 | -2.754 | 0/4/12 |
| trail_atr2p0_1r_notp | new | 14 | 57.1% | -0.116 | -6.497 | 0.983 | -1.299 | -3.557 | 0/6/8 |
| trail_atr2p5_1r_notp | old | 16 | 56.2% | 3.265 | -9.983 | 1.661 | -1.342 | -3.057 | 0/4/12 |
| trail_atr2p5_1r_notp | new | 14 | 50.0% | 3.464 | -2.916 | 1.486 | -1.299 | -2.490 | 0/6/8 |
| trail_atr2p0_15r_notp | old | 16 | 75.0% | 7.164 | -6.085 | 2.536 | -1.342 | -2.754 | 0/4/12 |
| trail_atr2p0_15r_notp | new | 14 | 57.1% | 7.232 | +0.852 | 2.043 | -1.299 | -2.490 | 0/6/8 |
| trail_atr2p5_15r_notp | old | 16 | 75.0% | 5.958 | -7.290 | 2.277 | -1.342 | -2.953 | 0/4/12 |
| trail_atr2p5_15r_notp | new | 14 | 57.1% | 6.168 | -0.213 | 1.889 | -1.299 | -2.490 | 0/6/8 |

## 3. dev / val

| variant | split | n | net R | PF | worst | maxDD |
|---|---|---:|---:|---:|---:|---:|
| trail_none | dev | 28 | 19.147 | 2.637 | -1.342 | -2.490 |
| trail_none | val | 2 | 0.482 | 1.436 | -1.105 | -1.105 |
| trail_be_1r | dev | 28 | 4.258 | 1.323 | -1.342 | -3.172 |
| trail_be_1r | val | 2 | 0.482 | 1.436 | -1.105 | -1.105 |
| trail_atr2p5_1r_tp | dev | 28 | 4.279 | 1.390 | -1.342 | -3.057 |
| trail_atr2p5_1r_tp | val | 2 | 0.482 | 1.436 | -1.105 | -1.105 |
| trail_atr2p0_1r_tp | dev | 28 | 3.653 | 1.348 | -1.342 | -3.557 |
| trail_atr2p0_1r_tp | val | 2 | 0.482 | 1.436 | -1.105 | -1.105 |
| trail_atr1p5_1r_tp | dev | 28 | 2.814 | 1.268 | -1.342 | -3.360 |
| trail_atr1p5_1r_tp | val | 2 | 0.482 | 1.436 | -1.105 | -1.105 |
| trail_atr1p5_1r_notp | dev | 28 | 4.585 | 1.437 | -1.342 | -3.360 |
| trail_atr1p5_1r_notp | val | 2 | 0.282 | 1.255 | -1.105 | -1.105 |
| trail_atr2p0_1r_notp | dev | 28 | 3.704 | 1.353 | -1.342 | -3.557 |
| trail_atr2p0_1r_notp | val | 2 | 0.087 | 1.078 | -1.105 | -1.105 |
| trail_atr2p5_1r_notp | dev | 28 | 6.838 | 1.623 | -1.342 | -3.057 |
| trail_atr2p5_1r_notp | val | 2 | -0.109 | 0.901 | -1.105 | -1.105 |
| trail_atr2p0_15r_notp | dev | 28 | 14.310 | 2.363 | -1.342 | -2.754 |
| trail_atr2p0_15r_notp | val | 2 | 0.087 | 1.078 | -1.105 | -1.105 |
| trail_atr2p5_15r_notp | dev | 28 | 12.235 | 2.166 | -1.342 | -2.953 |
| trail_atr2p5_15r_notp | val | 2 | -0.109 | 0.901 | -1.105 | -1.105 |

## 4. exit reasons (full)

| variant | tp | sl | trail | open_end | busy | enter | closed |
|---|---:|---:|---:|---:|---:|---:|---:|
| trail_none | 19 | 11 | 0 | 0 | 4 | 34 | 30 |
| trail_be_1r | 11 | 10 | 9 | 0 | 4 | 34 | 30 |
| trail_atr2p5_1r_tp | 8 | 10 | 12 | 0 | 4 | 34 | 30 |
| trail_atr2p0_1r_tp | 7 | 10 | 13 | 0 | 4 | 34 | 30 |
| trail_atr1p5_1r_tp | 4 | 10 | 16 | 0 | 4 | 34 | 30 |
| trail_atr1p5_1r_notp | 0 | 10 | 20 | 0 | 4 | 34 | 30 |
| trail_atr2p0_1r_notp | 0 | 10 | 20 | 0 | 4 | 34 | 30 |
| trail_atr2p5_1r_notp | 0 | 10 | 20 | 0 | 4 | 34 | 30 |
| trail_atr2p0_15r_notp | 0 | 10 | 20 | 0 | 4 | 34 | 30 |
| trail_atr2p5_15r_notp | 0 | 10 | 20 | 0 | 4 | 34 | 30 |

## 5. notes / limits

- 30 closed / val 2 / single asset；trailing 的效果可能由少数交易驱动；必须看 old/new、PF/worst/maxDD，不仅 net。
- 该研究只比较 exit overlay；不改变 entry；最终是否采用看 old/new 一致性与经济意义；候选 v1.1 仍需 forward/audit。
- gap-through：若 next bar open 已跳过 stop，按 open∓/±slip 成交（保守；v1 baseline 0 gap，数字不变）；无资金费/额外滑点。


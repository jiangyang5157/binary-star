# Step4-BTC v1.1 — trailing overlay research（0 LLM；entry frozen）

> release=`ema_adx_band_btc_v1`; strategy=`ema_adx_band`; symbol=BTCUSDT; root=`/Users/yangjiang/workspace/binary-star/data`; variants=`research/step4/configs/ema_adx_band_trailing_round2.yaml`; elapsed=40.5s.

## 口径（pre-registered）

- 入场/参数完全冻结为 `ema_adx_band_btc_v1`；只改 exit overlay；baseline = fixed SL 2.5 ATR / TP 2R。
- **BE**：MFE≥activation_r 后 stop→entry；**ATR trail**：stop=extreme−/+trail_atr×ATR_entry（只收紧）；keep_tp=true 保留 2R TP；false 去掉 TP。
- 更新只用**已收盘 bar**，下一根才生效（无 intrabar/未来）；每根 bar **stop first**，再 TP；SL/trail 成交=stop∓/±sl_buffer；TP=tp；fee=2×taker×entry。
- 单 symbol 单仓位；exit 改变可能改变后续 busy/可交易信号（path effect）；不重调任何入场参数。

## 1. Full 720d comparison（baseline 在前）

| variant | n | win | net R | Δnet vs base | gross R | fee R | avg R | avgWin | avgLoss | payoff | PF | worst | maxDD | TP/SL/trail | fill/sig | checks |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---|
| trail_none | 30 | 63.3% | 19.629 | +0.000 | 26.440 | 6.810 | 0.654 | 1.707 | -1.164 | 1.467 | 2.533 | -1.342 | -2.490 | 19/11/0 | 0.88 | ✅ |
| trail_atr2p0_2r_floor2p0_notp | 30 | 63.3% | 23.852 | +4.223 | 30.662 | 6.810 | 0.795 | 1.929 | -1.164 | 1.658 | 2.863 | -1.342 | -2.490 | 0/11/19 | 0.88 | ✅ |
| trail_atr2p5_2r_floor2p0_notp | 30 | 63.3% | 23.417 | +3.788 | 30.228 | 6.810 | 0.781 | 1.906 | -1.164 | 1.638 | 2.829 | -1.342 | -2.490 | 0/11/19 | 0.88 | ✅ |
| trail_atr3p0_2r_floor2p0_notp | 30 | 63.3% | 23.025 | +3.396 | 29.835 | 6.810 | 0.767 | 1.886 | -1.164 | 1.620 | 2.799 | -1.342 | -2.490 | 0/11/19 | 0.88 | ✅ |
| trail_atr4p0_2r_floor2p0_notp | 30 | 63.3% | 23.638 | +4.009 | 30.448 | 6.810 | 0.788 | 1.918 | -1.164 | 1.648 | 2.847 | -1.342 | -2.490 | 0/11/19 | 0.88 | ✅ |
| trail_atr2p5_2r_floor1p5_notp | 30 | 63.3% | 25.545 | +5.916 | 32.356 | 6.810 | 0.852 | 2.018 | -1.164 | 1.734 | 2.996 | -1.342 | -2.490 | 0/11/19 | 0.88 | ✅ |
| trail_atr3p0_2r_floor1p5_notp | 30 | 63.3% | 25.465 | +5.836 | 32.275 | 6.810 | 0.849 | 2.014 | -1.164 | 1.731 | 2.989 | -1.342 | -2.490 | 0/11/19 | 0.88 | ✅ |
| trail_atr2p5_2r_floor1p0_notp | 30 | 63.3% | 24.449 | +4.819 | 31.259 | 6.810 | 0.815 | 1.960 | -1.164 | 1.685 | 2.910 | -1.342 | -2.674 | 0/11/19 | 0.88 | ✅ |
| trail_atr2p5_15r_floor1p0_notp | 30 | 66.7% | 13.761 | -5.869 | 20.571 | 6.810 | 0.459 | 1.268 | -1.160 | 1.093 | 2.186 | -1.342 | -2.710 | 0/10/20 | 0.88 | ✅ |
| trail_atr3p0_15r_floor1p0_notp | 30 | 66.7% | 14.605 | -5.024 | 21.415 | 6.810 | 0.487 | 1.310 | -1.160 | 1.129 | 2.259 | -1.342 | -2.710 | 0/10/20 | 0.88 | ✅ |
| trail_atr3p0_2r_floor2p0_tp | 30 | 63.3% | 19.629 | +0.000 | 26.440 | 6.810 | 0.654 | 1.707 | -1.164 | 1.467 | 2.533 | -1.342 | -2.490 | 19/11/0 | 0.88 | ✅ |

## 2. old / new（时间两半）

| variant | split | n | win | net R | Δnet vs base | PF | worst | maxDD | TP/SL/trail |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| trail_none | old | 16 | 68.8% | 13.248 | +0.000 | 3.259 | -1.342 | -2.443 | 11/5/0 |
| trail_none | new | 14 | 57.1% | 6.381 | +0.000 | 1.920 | -1.299 | -2.490 | 8/6/0 |
| trail_atr2p0_2r_floor2p0_notp | old | 16 | 68.8% | 12.788 | -0.461 | 3.181 | -1.342 | -2.443 | 0/5/11 |
| trail_atr2p0_2r_floor2p0_notp | new | 14 | 57.1% | 11.064 | +4.684 | 2.595 | -1.299 | -2.490 | 0/6/8 |
| trail_atr2p5_2r_floor2p0_notp | old | 16 | 68.8% | 12.571 | -0.678 | 3.144 | -1.342 | -2.443 | 0/5/11 |
| trail_atr2p5_2r_floor2p0_notp | new | 14 | 57.1% | 10.847 | +4.466 | 2.564 | -1.299 | -2.490 | 0/6/8 |
| trail_atr3p0_2r_floor2p0_notp | old | 16 | 68.8% | 12.375 | -0.874 | 3.110 | -1.342 | -2.443 | 0/5/11 |
| trail_atr3p0_2r_floor2p0_notp | new | 14 | 57.1% | 10.650 | +4.269 | 2.535 | -1.299 | -2.490 | 0/6/8 |
| trail_atr4p0_2r_floor2p0_notp | old | 16 | 68.8% | 11.983 | -1.265 | 3.043 | -1.342 | -2.443 | 0/5/11 |
| trail_atr4p0_2r_floor2p0_notp | new | 14 | 57.1% | 11.655 | +5.274 | 2.680 | -1.299 | -2.490 | 0/6/8 |
| trail_atr2p5_2r_floor1p5_notp | old | 16 | 68.8% | 12.119 | -1.130 | 3.067 | -1.342 | -2.443 | 0/5/11 |
| trail_atr2p5_2r_floor1p5_notp | new | 14 | 57.1% | 13.427 | +7.046 | 2.936 | -1.299 | -2.490 | 0/6/8 |
| trail_atr3p0_2r_floor1p5_notp | old | 16 | 68.8% | 12.630 | -0.619 | 3.154 | -1.342 | -2.443 | 0/5/11 |
| trail_atr3p0_2r_floor1p5_notp | new | 14 | 57.1% | 12.835 | +6.454 | 2.850 | -1.299 | -2.490 | 0/6/8 |
| trail_atr2p5_2r_floor1p0_notp | old | 16 | 68.8% | 11.423 | -1.826 | 2.948 | -1.342 | -2.674 | 0/5/11 |
| trail_atr2p5_2r_floor1p0_notp | new | 14 | 57.1% | 13.026 | +6.645 | 2.878 | -1.299 | -2.490 | 0/6/8 |
| trail_atr2p5_15r_floor1p0_notp | old | 16 | 75.0% | 7.502 | -5.747 | 2.608 | -1.342 | -2.710 | 0/4/12 |
| trail_atr2p5_15r_floor1p0_notp | new | 14 | 57.1% | 6.259 | -0.122 | 1.902 | -1.299 | -2.490 | 0/6/8 |
| trail_atr3p0_15r_floor1p0_notp | old | 16 | 75.0% | 8.368 | -4.881 | 2.794 | -1.342 | -2.710 | 0/4/12 |
| trail_atr3p0_15r_floor1p0_notp | new | 14 | 57.1% | 6.237 | -0.144 | 1.899 | -1.299 | -2.490 | 0/6/8 |
| trail_atr3p0_2r_floor2p0_tp | old | 16 | 68.8% | 13.248 | +0.000 | 3.259 | -1.342 | -2.443 | 11/5/0 |
| trail_atr3p0_2r_floor2p0_tp | new | 14 | 57.1% | 6.381 | +0.000 | 1.920 | -1.299 | -2.490 | 8/6/0 |

## 3. dev / val

| variant | split | n | net R | PF | worst | maxDD |
|---|---|---:|---:|---:|---:|---:|
| trail_none | dev | 28 | 19.147 | 2.637 | -1.342 | -2.490 |
| trail_none | val | 2 | 0.482 | 1.436 | -1.105 | -1.105 |
| trail_atr2p0_2r_floor2p0_notp | dev | 28 | 23.347 | 2.996 | -1.342 | -2.490 |
| trail_atr2p0_2r_floor2p0_notp | val | 2 | 0.504 | 1.456 | -1.105 | -1.105 |
| trail_atr2p5_2r_floor2p0_notp | dev | 28 | 22.913 | 2.959 | -1.342 | -2.490 |
| trail_atr2p5_2r_floor2p0_notp | val | 2 | 0.504 | 1.456 | -1.105 | -1.105 |
| trail_atr3p0_2r_floor2p0_notp | dev | 28 | 22.520 | 2.926 | -1.342 | -2.490 |
| trail_atr3p0_2r_floor2p0_notp | val | 2 | 0.504 | 1.456 | -1.105 | -1.105 |
| trail_atr4p0_2r_floor2p0_notp | dev | 28 | 23.133 | 2.978 | -1.342 | -2.490 |
| trail_atr4p0_2r_floor2p0_notp | val | 2 | 0.504 | 1.456 | -1.105 | -1.105 |
| trail_atr2p5_2r_floor1p5_notp | dev | 28 | 25.541 | 3.184 | -1.342 | -2.490 |
| trail_atr2p5_2r_floor1p5_notp | val | 2 | 0.004 | 1.004 | -1.105 | -1.105 |
| trail_atr3p0_2r_floor1p5_notp | dev | 28 | 25.460 | 3.177 | -1.342 | -2.490 |
| trail_atr3p0_2r_floor1p5_notp | val | 2 | 0.004 | 1.004 | -1.105 | -1.105 |
| trail_atr2p5_2r_floor1p0_notp | dev | 28 | 24.558 | 3.100 | -1.342 | -2.674 |
| trail_atr2p5_2r_floor1p0_notp | val | 2 | -0.109 | 0.901 | -1.105 | -1.105 |
| trail_atr2p5_15r_floor1p0_notp | dev | 28 | 13.870 | 2.321 | -1.342 | -2.710 |
| trail_atr2p5_15r_floor1p0_notp | val | 2 | -0.109 | 0.901 | -1.105 | -1.105 |
| trail_atr3p0_15r_floor1p0_notp | dev | 28 | 14.909 | 2.420 | -1.342 | -2.710 |
| trail_atr3p0_15r_floor1p0_notp | val | 2 | -0.304 | 0.725 | -1.105 | -1.105 |
| trail_atr3p0_2r_floor2p0_tp | dev | 28 | 19.147 | 2.637 | -1.342 | -2.490 |
| trail_atr3p0_2r_floor2p0_tp | val | 2 | 0.482 | 1.436 | -1.105 | -1.105 |

## 4. exit reasons (full)

| variant | tp | sl | trail | open_end | busy | enter | closed |
|---|---:|---:|---:|---:|---:|---:|---:|
| trail_none | 19 | 11 | 0 | 0 | 4 | 34 | 30 |
| trail_atr2p0_2r_floor2p0_notp | 0 | 11 | 19 | 0 | 4 | 34 | 30 |
| trail_atr2p5_2r_floor2p0_notp | 0 | 11 | 19 | 0 | 4 | 34 | 30 |
| trail_atr3p0_2r_floor2p0_notp | 0 | 11 | 19 | 0 | 4 | 34 | 30 |
| trail_atr4p0_2r_floor2p0_notp | 0 | 11 | 19 | 0 | 4 | 34 | 30 |
| trail_atr2p5_2r_floor1p5_notp | 0 | 11 | 19 | 0 | 4 | 34 | 30 |
| trail_atr3p0_2r_floor1p5_notp | 0 | 11 | 19 | 0 | 4 | 34 | 30 |
| trail_atr2p5_2r_floor1p0_notp | 0 | 11 | 19 | 0 | 4 | 34 | 30 |
| trail_atr2p5_15r_floor1p0_notp | 0 | 10 | 20 | 0 | 4 | 34 | 30 |
| trail_atr3p0_15r_floor1p0_notp | 0 | 10 | 20 | 0 | 4 | 34 | 30 |
| trail_atr3p0_2r_floor2p0_tp | 19 | 11 | 0 | 0 | 4 | 34 | 30 |

## 5. notes / limits

- 30 closed / val 2 / single asset；trailing 的效果可能由少数交易驱动；必须看 old/new、PF/worst/maxDD，不仅 net。
- 该研究只比较 exit overlay；不改变 entry；最终是否采用看 old/new 一致性与经济意义；候选 v1.1 仍需 forward/audit。
- gap-through：若 next bar open 已跳过 stop，按 open∓/±slip 成交（保守；v1 baseline 0 gap，数字不变）；无资金费/额外滑点。


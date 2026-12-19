# Step4 research run（0 LLM）

> variants=`research/step4/configs/vp_regime_round2.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['BTCUSDT', 'XAUTUSDT']; observations={'BTCUSDT': 8717, 'XAUTUSDT': 8717}; read_mode=none; fixed SL/TP; elapsed=16.4s.

## Variant `vp_trend_wide1p5_adx22`

H6 — range off; trend stop 1.5 ATR + macro ADX>=22

- strategy_hash: `e00f601435fa`

- BTCUSDT [full] decisions=8717 enter=50 timeout=13 busy=12 closed=25 win=44.0% netR=-5.255 grossR=6.197 feeR=11.452 avgR=-0.210 maxDD=-8.63 TP/SL=11/14
- BTCUSDT [dev] decisions=5664 enter=31 timeout=9 busy=7 closed=15 win=46.7% netR=-2.826 grossR=5.467 feeR=8.294 avgR=-0.188 maxDD=-8.63 TP/SL=7/8
- BTCUSDT [val] decisions=3053 enter=19 timeout=4 busy=5 closed=10 win=40.0% netR=-2.429 grossR=0.729 feeR=3.159 avgR=-0.243 maxDD=-7.61 TP/SL=4/6
- XAUTUSDT [full] decisions=8717 enter=111 timeout=22 busy=35 closed=54 win=25.9% netR=-34.758 grossR=-1.402 feeR=33.357 avgR=-0.644 maxDD=-38.97 TP/SL=14/40
- XAUTUSDT [dev] decisions=5664 enter=56 timeout=8 busy=18 closed=30 win=30.0% netR=-16.645 grossR=3.272 feeR=19.917 avgR=-0.555 maxDD=-20.86 TP/SL=9/21
- XAUTUSDT [val] decisions=3053 enter=55 timeout=14 busy=17 closed=24 win=20.8% netR=-18.114 grossR=-4.674 feeR=13.440 avgR=-0.755 maxDD=-19.78 TP/SL=5/19

| variant | split | symbol | n | win | net R | avg R | gross R | fee R | avgWinR | avgLossR | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_trend_wide1p5_adx22 | dev | BTCUSDT | 15 | 46.7% | -2.826 | -0.188 | 5.467 | 8.294 | 1.41 | -1.59 | -8.63 | 7/8 |
| vp_trend_wide1p5_adx22 | val | BTCUSDT | 10 | 40.0% | -2.429 | -0.243 | 0.729 | 3.159 | 1.30 | -1.27 | -7.61 | 4/6 |
| vp_trend_wide1p5_adx22 | full | BTCUSDT | 25 | 44.0% | -5.255 | -0.210 | 6.197 | 11.452 | 1.37 | -1.45 | -8.63 | 11/14 |
| vp_trend_wide1p5_adx22 | dev | XAUTUSDT | 30 | 30.0% | -16.645 | -0.555 | 3.272 | 19.917 | 2.13 | -1.71 | -20.86 | 9/21 |
| vp_trend_wide1p5_adx22 | val | XAUTUSDT | 24 | 20.8% | -18.114 | -0.755 | -4.674 | 13.440 | 2.21 | -1.53 | -19.78 | 5/19 |
| vp_trend_wide1p5_adx22 | full | XAUTUSDT | 54 | 25.9% | -34.758 | -0.644 | -1.402 | 33.357 | 2.16 | -1.63 | -38.97 | 14/40 |

### Branch（full）

| variant | symbol | branch | closed | win | net R | gross R | fee R | avg R |
|---|---|---|---:|---:|---:|---:|---:|---:|
| vp_trend_wide1p5_adx22 | BTCUSDT | trend | 25 | 44.0% | -5.255 | 6.197 | 11.452 | -0.210 |
| vp_trend_wide1p5_adx22 | XAUTUSDT | trend | 54 | 25.9% | -34.758 | -1.402 | 33.357 | -0.644 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 2649, 'rr_net_failed': 2418, 'rr_failed': 1870, 'no_trigger': 1536, 'branch_disabled': 1298, 'regime_ambiguous': 1282, 'macro_adx_low': 1002, 'entry_distance_failed': 908, 'no_regime': 900}, 'XAUTUSDT': {'risk_gate': 2526, 'rr_net_failed': 2294, 'no_trigger': 1618, 'rr_failed': 1503, 'branch_disabled': 1390, 'regime_ambiguous': 1186, 'entry_distance_failed': 1095, 'no_regime': 944, 'macro_adx_low': 935, 'no_target': 7}}

## Variant `vp_trend_wide1p5_no_bos`

H7 — range off; trend stop 1.5 ATR + no BOS trigger (CHoCH/pattern only)

- strategy_hash: `f3f58d2916fe`

- BTCUSDT [full] decisions=8717 enter=55 timeout=15 busy=9 closed=31 win=38.7% netR=-12.027 grossR=3.302 feeR=15.329 avgR=-0.388 maxDD=-14.55 TP/SL=12/19
- BTCUSDT [dev] decisions=5664 enter=38 timeout=12 busy=6 closed=20 win=40.0% netR=-8.218 grossR=3.875 feeR=12.094 avgR=-0.411 maxDD=-11.40 TP/SL=8/12
- BTCUSDT [val] decisions=3053 enter=17 timeout=3 busy=3 closed=11 win=36.4% netR=-3.809 grossR=-0.574 feeR=3.235 avgR=-0.346 maxDD=-8.91 TP/SL=4/7
- XAUTUSDT [full] decisions=8717 enter=110 timeout=26 busy=28 closed=56 win=21.4% netR=-51.398 grossR=-12.657 feeR=38.740 avgR=-0.918 maxDD=-51.40 TP/SL=12/44
- XAUTUSDT [dev] decisions=5664 enter=62 timeout=10 busy=17 closed=35 win=22.9% netR=-32.183 grossR=-7.751 feeR=24.431 avgR=-0.920 maxDD=-32.18 TP/SL=8/27
- XAUTUSDT [val] decisions=3053 enter=48 timeout=16 busy=11 closed=21 win=19.0% netR=-19.215 grossR=-4.906 feeR=14.309 avgR=-0.915 maxDD=-19.22 TP/SL=4/17

| variant | split | symbol | n | win | net R | avg R | gross R | fee R | avgWinR | avgLossR | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_trend_wide1p5_no_bos | dev | BTCUSDT | 20 | 40.0% | -8.218 | -0.411 | 3.875 | 12.094 | 1.50 | -1.68 | -11.40 | 8/12 |
| vp_trend_wide1p5_no_bos | val | BTCUSDT | 11 | 36.4% | -3.809 | -0.346 | -0.574 | 3.235 | 1.28 | -1.27 | -8.91 | 4/7 |
| vp_trend_wide1p5_no_bos | full | BTCUSDT | 31 | 38.7% | -12.027 | -0.388 | 3.302 | 15.329 | 1.42 | -1.53 | -14.55 | 12/19 |
| vp_trend_wide1p5_no_bos | dev | XAUTUSDT | 35 | 22.9% | -32.183 | -0.920 | -7.751 | 24.431 | 1.83 | -1.73 | -32.18 | 8/27 |
| vp_trend_wide1p5_no_bos | val | XAUTUSDT | 21 | 19.0% | -19.215 | -0.915 | -4.906 | 14.309 | 2.23 | -1.65 | -19.22 | 4/17 |
| vp_trend_wide1p5_no_bos | full | XAUTUSDT | 56 | 21.4% | -51.398 | -0.918 | -12.657 | 38.740 | 1.96 | -1.70 | -51.40 | 12/44 |

### Branch（full）

| variant | symbol | branch | closed | win | net R | gross R | fee R | avg R |
|---|---|---|---:|---:|---:|---:|---:|---:|
| vp_trend_wide1p5_no_bos | BTCUSDT | trend | 31 | 38.7% | -12.027 | 3.302 | 15.329 | -0.388 |
| vp_trend_wide1p5_no_bos | XAUTUSDT | trend | 56 | 21.4% | -51.398 | -12.657 | 38.740 | -0.918 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 2843, 'rr_net_failed': 2601, 'no_trigger': 2069, 'rr_failed': 2013, 'branch_disabled': 1298, 'regime_ambiguous': 1282, 'entry_distance_failed': 979, 'no_regime': 900, 'macro_adx_low': 270}, 'XAUTUSDT': {'risk_gate': 2659, 'rr_net_failed': 2431, 'no_trigger': 2144, 'rr_failed': 1587, 'branch_disabled': 1390, 'regime_ambiguous': 1186, 'entry_distance_failed': 1146, 'no_regime': 944, 'macro_adx_low': 276, 'no_target': 8}}

## Variant `vp_trend_wide1p5_adx22_no_bos`

H8 — range off; trend stop 1.5 ATR + ADX>=22 + no BOS

- strategy_hash: `e06db84bb05d`

- BTCUSDT [full] decisions=8717 enter=38 timeout=9 busy=7 closed=22 win=40.9% netR=-5.982 grossR=3.617 feeR=9.599 avgR=-0.272 maxDD=-7.61 TP/SL=9/13
- BTCUSDT [dev] decisions=5664 enter=24 timeout=7 busy=4 closed=13 win=46.2% netR=-2.272 grossR=4.686 feeR=6.958 avgR=-0.175 maxDD=-6.70 TP/SL=6/7
- BTCUSDT [val] decisions=3053 enter=14 timeout=2 busy=3 closed=9 win=33.3% netR=-3.710 grossR=-1.069 feeR=2.641 avgR=-0.412 maxDD=-7.61 TP/SL=3/6
- XAUTUSDT [full] decisions=8717 enter=83 timeout=20 busy=21 closed=42 win=26.2% netR=-29.715 grossR=-1.860 feeR=27.855 avgR=-0.708 maxDD=-29.72 TP/SL=11/31
- XAUTUSDT [dev] decisions=5664 enter=46 timeout=7 busy=13 closed=26 win=26.9% netR=-20.175 grossR=-1.954 feeR=18.220 avgR=-0.776 maxDD=-20.17 TP/SL=7/19
- XAUTUSDT [val] decisions=3053 enter=37 timeout=13 busy=8 closed=16 win=25.0% netR=-9.541 grossR=0.094 feeR=9.635 avgR=-0.596 maxDD=-12.36 TP/SL=4/12

| variant | split | symbol | n | win | net R | avg R | gross R | fee R | avgWinR | avgLossR | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_trend_wide1p5_adx22_no_bos | dev | BTCUSDT | 13 | 46.2% | -2.272 | -0.175 | 4.686 | 6.958 | 1.45 | -1.56 | -6.70 | 6/7 |
| vp_trend_wide1p5_adx22_no_bos | val | BTCUSDT | 9 | 33.3% | -3.710 | -0.412 | -1.069 | 2.641 | 1.30 | -1.27 | -7.61 | 3/6 |
| vp_trend_wide1p5_adx22_no_bos | full | BTCUSDT | 22 | 40.9% | -5.982 | -0.272 | 3.617 | 9.599 | 1.40 | -1.43 | -7.61 | 9/13 |
| vp_trend_wide1p5_adx22_no_bos | dev | XAUTUSDT | 26 | 26.9% | -20.175 | -0.776 | -1.954 | 18.220 | 1.86 | -1.75 | -20.17 | 7/19 |
| vp_trend_wide1p5_adx22_no_bos | val | XAUTUSDT | 16 | 25.0% | -9.541 | -0.596 | 0.094 | 9.635 | 2.23 | -1.54 | -12.36 | 4/12 |
| vp_trend_wide1p5_adx22_no_bos | full | XAUTUSDT | 42 | 26.2% | -29.715 | -0.708 | -1.860 | 27.855 | 2.00 | -1.67 | -29.72 | 11/31 |

### Branch（full）

| variant | symbol | branch | closed | win | net R | gross R | fee R | avg R |
|---|---|---|---:|---:|---:|---:|---:|---:|
| vp_trend_wide1p5_adx22_no_bos | BTCUSDT | trend | 22 | 40.9% | -5.982 | 3.617 | 9.599 | -0.272 |
| vp_trend_wide1p5_adx22_no_bos | XAUTUSDT | trend | 42 | 26.2% | -29.715 | -1.860 | 27.855 | -0.708 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 2431, 'rr_net_failed': 2221, 'no_trigger': 1766, 'rr_failed': 1718, 'branch_disabled': 1298, 'regime_ambiguous': 1282, 'macro_adx_low': 1002, 'no_regime': 900, 'entry_distance_failed': 826}, 'XAUTUSDT': {'risk_gate': 2308, 'rr_net_failed': 2114, 'no_trigger': 1864, 'branch_disabled': 1390, 'rr_failed': 1382, 'regime_ambiguous': 1186, 'entry_distance_failed': 997, 'no_regime': 944, 'macro_adx_low': 935, 'no_target': 7}}

## Variant `vp_trend_wide2p0`

H9 — range off; trend stop 2.0 ATR (further reduce fee_R; cost geometry)

- strategy_hash: `27f8eb899ea7`

- BTCUSDT [full] decisions=8717 enter=26 timeout=6 busy=7 closed=13 win=23.1% netR=-11.522 grossR=-4.220 feeR=7.301 avgR=-0.886 maxDD=-13.04 TP/SL=3/10
- BTCUSDT [dev] decisions=5664 enter=23 timeout=5 busy=7 closed=11 win=27.3% netR=-9.034 grossR=-2.220 feeR=6.814 avgR=-0.821 maxDD=-12.14 TP/SL=3/8
- BTCUSDT [val] decisions=3053 enter=3 timeout=1 busy=0 closed=2 win=0.0% netR=-2.487 grossR=-2.000 feeR=0.487 avgR=-1.244 maxDD=-2.49 TP/SL=0/2
- XAUTUSDT [full] decisions=8717 enter=112 timeout=19 busy=39 closed=54 win=25.9% netR=-34.859 grossR=-5.973 feeR=28.887 avgR=-0.646 maxDD=-36.47 TP/SL=14/40
- XAUTUSDT [dev] decisions=5664 enter=54 timeout=8 busy=17 closed=29 win=31.0% netR=-15.482 grossR=1.238 feeR=16.720 avgR=-0.534 maxDD=-17.09 TP/SL=9/20
- XAUTUSDT [val] decisions=3053 enter=58 timeout=11 busy=22 closed=25 win=20.0% netR=-19.377 grossR=-7.210 feeR=12.167 avgR=-0.775 maxDD=-23.28 TP/SL=5/20

| variant | split | symbol | n | win | net R | avg R | gross R | fee R | avgWinR | avgLossR | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_trend_wide2p0 | dev | BTCUSDT | 11 | 27.3% | -9.034 | -0.821 | -2.220 | 6.814 | 1.48 | -1.68 | -12.14 | 3/8 |
| vp_trend_wide2p0 | val | BTCUSDT | 2 | 0.0% | -2.487 | -1.244 | -2.000 | 0.487 | — | -1.24 | -2.49 | 0/2 |
| vp_trend_wide2p0 | full | BTCUSDT | 13 | 23.1% | -11.522 | -0.886 | -4.220 | 7.301 | 1.48 | -1.60 | -13.04 | 3/10 |
| vp_trend_wide2p0 | dev | XAUTUSDT | 29 | 31.0% | -15.482 | -0.534 | 1.238 | 16.720 | 1.88 | -1.62 | -17.09 | 9/20 |
| vp_trend_wide2p0 | val | XAUTUSDT | 25 | 20.0% | -19.377 | -0.775 | -7.210 | 12.167 | 2.05 | -1.48 | -23.28 | 5/20 |
| vp_trend_wide2p0 | full | XAUTUSDT | 54 | 25.9% | -34.859 | -0.646 | -5.973 | 28.887 | 1.94 | -1.55 | -36.47 | 14/40 |

### Branch（full）

| variant | symbol | branch | closed | win | net R | gross R | fee R | avg R |
|---|---|---|---:|---:|---:|---:|---:|---:|
| vp_trend_wide2p0 | BTCUSDT | trend | 13 | 23.1% | -11.522 | -4.220 | 7.301 | -0.886 |
| vp_trend_wide2p0 | XAUTUSDT | trend | 54 | 25.9% | -34.859 | -5.973 | 28.887 | -0.646 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 3159, 'rr_net_failed': 3009, 'rr_failed': 2775, 'no_trigger': 1782, 'branch_disabled': 1298, 'regime_ambiguous': 1282, 'entry_distance_failed': 1077, 'no_regime': 900, 'macro_adx_low': 270}, 'XAUTUSDT': {'risk_gate': 2948, 'rr_net_failed': 2747, 'rr_failed': 2261, 'no_trigger': 1853, 'branch_disabled': 1390, 'entry_distance_failed': 1265, 'regime_ambiguous': 1186, 'no_regime': 944, 'macro_adx_low': 276, 'no_target': 8}}


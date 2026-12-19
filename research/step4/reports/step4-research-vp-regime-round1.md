# Step4 research run（0 LLM）

> variants=`research/step4/configs/vp_regime_round1.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['BTCUSDT', 'XAUTUSDT']; observations={'BTCUSDT': 8717, 'XAUTUSDT': 8717}; read_mode=none; fixed SL/TP; elapsed=17.7s.

## Variant `vp_range_off`

H1 — disable range branch (baseline range 0% win, 14 closed)

- strategy_hash: `fed2b221959e`

- BTCUSDT [full] decisions=8717 enter=286 timeout=69 busy=82 closed=135 win=29.6% netR=-89.182 grossR=-8.584 feeR=80.598 avgR=-0.661 maxDD=-90.58 TP/SL=40/95
- BTCUSDT [dev] decisions=5664 enter=141 timeout=32 busy=38 closed=71 win=33.8% netR=-43.577 grossR=7.329 feeR=50.906 avgR=-0.614 maxDD=-51.75 TP/SL=24/47
- BTCUSDT [val] decisions=3053 enter=145 timeout=37 busy=44 closed=64 win=25.0% netR=-45.605 grossR=-15.913 feeR=29.692 avgR=-0.713 maxDD=-49.56 TP/SL=16/48
- XAUTUSDT [full] decisions=8717 enter=206 timeout=38 busy=66 closed=101 win=18.8% netR=-110.859 grossR=-20.589 feeR=90.270 avgR=-1.098 maxDD=-111.97 TP/SL=19/82
- XAUTUSDT [dev] decisions=5664 enter=104 timeout=20 busy=30 closed=54 win=22.2% netR=-50.380 grossR=-0.410 feeR=49.969 avgR=-0.933 maxDD=-51.49 TP/SL=12/42
- XAUTUSDT [val] decisions=3053 enter=102 timeout=18 busy=36 closed=47 win=14.9% netR=-60.480 grossR=-20.179 feeR=40.301 avgR=-1.287 maxDD=-60.48 TP/SL=7/40

| variant | split | symbol | n | win | net R | avg R | gross R | fee R | avgWinR | avgLossR | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_range_off | dev | BTCUSDT | 71 | 33.8% | -43.577 | -0.614 | 7.329 | 50.906 | 1.66 | -1.77 | -51.75 | 24/47 |
| vp_range_off | val | BTCUSDT | 64 | 25.0% | -45.605 | -0.713 | -15.913 | 29.692 | 1.45 | -1.43 | -49.56 | 16/48 |
| vp_range_off | full | BTCUSDT | 135 | 29.6% | -89.182 | -0.661 | -8.584 | 80.598 | 1.57 | -1.60 | -90.58 | 40/95 |
| vp_range_off | dev | XAUTUSDT | 54 | 22.2% | -50.380 | -0.933 | -0.410 | 49.969 | 2.68 | -1.97 | -51.49 | 12/42 |
| vp_range_off | val | XAUTUSDT | 47 | 14.9% | -60.480 | -1.287 | -20.179 | 40.301 | 1.98 | -1.86 | -60.48 | 7/40 |
| vp_range_off | full | XAUTUSDT | 101 | 18.8% | -110.859 | -1.098 | -20.589 | 90.270 | 2.42 | -1.91 | -111.97 | 19/82 |

### Branch（full）

| variant | symbol | branch | closed | win | net R | gross R | fee R | avg R |
|---|---|---|---:|---:|---:|---:|---:|---:|
| vp_range_off | BTCUSDT | trend | 135 | 29.6% | -89.182 | -8.584 | 80.598 | -0.661 |
| vp_range_off | XAUTUSDT | trend | 101 | 18.8% | -110.859 | -20.589 | 90.270 | -1.098 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 2899, 'rr_net_failed': 2425, 'no_trigger': 1782, 'branch_disabled': 1298, 'regime_ambiguous': 1282, 'rr_failed': 1116, 'entry_distance_failed': 1077, 'no_regime': 900, 'macro_adx_low': 270}, 'XAUTUSDT': {'risk_gate': 2854, 'rr_net_failed': 2457, 'no_trigger': 1853, 'branch_disabled': 1390, 'entry_distance_failed': 1265, 'regime_ambiguous': 1186, 'no_regime': 944, 'rr_failed': 878, 'macro_adx_low': 276, 'no_target': 8}}

## Variant `vp_trend_wide_stop`

H2 — range off; trend stop 1.5 ATR (reduce fee_R / cost geometry)

- strategy_hash: `bf1cc2b83cfa`

- BTCUSDT [full] decisions=8717 enter=76 timeout=20 busy=17 closed=39 win=35.9% netR=-19.100 grossR=1.105 feeR=20.205 avgR=-0.490 maxDD=-21.82 TP/SL=14/25
- BTCUSDT [dev] decisions=5664 enter=50 timeout=14 busy=10 closed=26 win=34.6% netR=-15.370 grossR=0.656 feeR=16.026 avgR=-0.591 maxDD=-18.46 TP/SL=9/17
- BTCUSDT [val] decisions=3053 enter=26 timeout=6 busy=7 closed=13 win=38.5% netR=-3.730 grossR=0.449 feeR=4.179 avgR=-0.287 maxDD=-9.08 TP/SL=5/8
- XAUTUSDT [full] decisions=8717 enter=142 timeout=27 busy=47 closed=68 win=22.1% netR=-56.683 grossR=-12.199 feeR=44.483 avgR=-0.834 maxDD=-59.43 TP/SL=15/53
- XAUTUSDT [dev] decisions=5664 enter=73 timeout=11 busy=23 closed=39 win=25.6% netR=-28.594 grossR=-2.525 feeR=26.069 avgR=-0.733 maxDD=-31.34 TP/SL=10/29
- XAUTUSDT [val] decisions=3053 enter=69 timeout=16 busy=24 closed=29 win=17.2% netR=-28.088 grossR=-9.674 feeR=18.414 avgR=-0.969 maxDD=-28.09 TP/SL=5/24

| variant | split | symbol | n | win | net R | avg R | gross R | fee R | avgWinR | avgLossR | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_trend_wide_stop | dev | BTCUSDT | 26 | 34.6% | -15.370 | -0.591 | 0.656 | 16.026 | 1.47 | -1.68 | -18.46 | 9/17 |
| vp_trend_wide_stop | val | BTCUSDT | 13 | 38.5% | -3.730 | -0.287 | 0.449 | 4.179 | 1.31 | -1.29 | -9.08 | 5/8 |
| vp_trend_wide_stop | full | BTCUSDT | 39 | 35.9% | -19.100 | -0.490 | 1.105 | 20.205 | 1.41 | -1.56 | -21.82 | 14/25 |
| vp_trend_wide_stop | dev | XAUTUSDT | 39 | 25.6% | -28.594 | -0.733 | -2.525 | 26.069 | 2.08 | -1.70 | -31.34 | 10/29 |
| vp_trend_wide_stop | val | XAUTUSDT | 29 | 17.2% | -28.088 | -0.969 | -9.674 | 18.414 | 2.21 | -1.63 | -28.09 | 5/24 |
| vp_trend_wide_stop | full | XAUTUSDT | 68 | 22.1% | -56.683 | -0.834 | -12.199 | 44.483 | 2.12 | -1.67 | -59.43 | 15/53 |

### Branch（full）

| variant | symbol | branch | closed | win | net R | gross R | fee R | avg R |
|---|---|---|---:|---:|---:|---:|---:|---:|
| vp_trend_wide_stop | BTCUSDT | trend | 39 | 35.9% | -19.100 | 1.105 | 20.205 | -0.490 |
| vp_trend_wide_stop | XAUTUSDT | trend | 68 | 22.1% | -56.683 | -12.199 | 44.483 | -0.834 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 3109, 'rr_net_failed': 2843, 'rr_failed': 2196, 'no_trigger': 1782, 'branch_disabled': 1298, 'regime_ambiguous': 1282, 'entry_distance_failed': 1077, 'no_regime': 900, 'macro_adx_low': 270}, 'XAUTUSDT': {'risk_gate': 2918, 'rr_net_failed': 2648, 'no_trigger': 1853, 'rr_failed': 1726, 'branch_disabled': 1390, 'entry_distance_failed': 1265, 'regime_ambiguous': 1186, 'no_regime': 944, 'macro_adx_low': 276, 'no_target': 8}}

## Variant `vp_trend_adx22`

H3 — range off; macro ADX >= 22 (stronger trend filter; baseline min 15)

- strategy_hash: `68c7641a340c`

- BTCUSDT [full] decisions=8717 enter=240 timeout=57 busy=70 closed=113 win=31.9% netR=-64.038 grossR=-0.688 feeR=63.350 avgR=-0.567 maxDD=-65.43 TP/SL=36/77
- BTCUSDT [dev] decisions=5664 enter=108 timeout=23 busy=29 closed=56 win=37.5% netR=-25.532 grossR=11.759 feeR=37.291 avgR=-0.456 maxDD=-33.71 TP/SL=21/35
- BTCUSDT [val] decisions=3053 enter=132 timeout=34 busy=41 closed=57 win=26.3% netR=-38.506 grossR=-12.446 feeR=26.060 avgR=-0.676 maxDD=-42.46 TP/SL=15/42
- XAUTUSDT [full] decisions=8717 enter=165 timeout=32 busy=53 closed=80 win=20.0% netR=-77.621 grossR=-9.599 feeR=68.022 avgR=-0.970 maxDD=-80.41 TP/SL=16/64
- XAUTUSDT [dev] decisions=5664 enter=83 timeout=16 busy=27 closed=40 win=25.0% netR=-29.565 grossR=6.560 feeR=36.125 avgR=-0.739 maxDD=-32.36 TP/SL=10/30
- XAUTUSDT [val] decisions=3053 enter=82 timeout=16 busy=26 closed=40 win=15.0% netR=-48.057 grossR=-16.159 feeR=31.898 avgR=-1.201 maxDD=-48.06 TP/SL=6/34

| variant | split | symbol | n | win | net R | avg R | gross R | fee R | avgWinR | avgLossR | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_trend_adx22 | dev | BTCUSDT | 56 | 37.5% | -25.532 | -0.456 | 11.759 | 37.291 | 1.61 | -1.70 | -33.71 | 21/35 |
| vp_trend_adx22 | val | BTCUSDT | 57 | 26.3% | -38.506 | -0.676 | -12.446 | 26.060 | 1.41 | -1.42 | -42.46 | 15/42 |
| vp_trend_adx22 | full | BTCUSDT | 113 | 31.9% | -64.038 | -0.567 | -0.688 | 63.350 | 1.53 | -1.55 | -65.43 | 36/77 |
| vp_trend_adx22 | dev | XAUTUSDT | 40 | 25.0% | -29.565 | -0.739 | 6.560 | 36.125 | 2.86 | -1.94 | -32.36 | 10/30 |
| vp_trend_adx22 | val | XAUTUSDT | 40 | 15.0% | -48.057 | -1.201 | -16.159 | 31.898 | 2.10 | -1.78 | -48.06 | 6/34 |
| vp_trend_adx22 | full | XAUTUSDT | 80 | 20.0% | -77.621 | -0.970 | -9.599 | 68.022 | 2.57 | -1.86 | -80.41 | 16/64 |

### Branch（full）

| variant | symbol | branch | closed | win | net R | gross R | fee R | avg R |
|---|---|---|---:|---:|---:|---:|---:|---:|
| vp_trend_adx22 | BTCUSDT | trend | 113 | 31.9% | -64.038 | -0.688 | 63.350 | -0.567 |
| vp_trend_adx22 | XAUTUSDT | trend | 80 | 20.0% | -77.621 | -9.599 | 68.022 | -0.970 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 2459, 'rr_net_failed': 2051, 'no_trigger': 1536, 'branch_disabled': 1298, 'regime_ambiguous': 1282, 'macro_adx_low': 1002, 'rr_failed': 958, 'entry_distance_failed': 908, 'no_regime': 900}, 'XAUTUSDT': {'risk_gate': 2472, 'rr_net_failed': 2125, 'no_trigger': 1618, 'branch_disabled': 1390, 'regime_ambiguous': 1186, 'entry_distance_failed': 1095, 'no_regime': 944, 'macro_adx_low': 935, 'rr_failed': 759, 'no_target': 7}}

## Variant `vp_trend_no_bos`

H4 — range off; no BOS trigger (CHoCH or reversal pattern only; BOS may be late/chasing)

- strategy_hash: `1c320895ca53`

- BTCUSDT [full] decisions=8717 enter=230 timeout=57 busy=57 closed=116 win=32.8% netR=-65.264 grossR=2.910 feeR=68.173 avgR=-0.563 maxDD=-66.66 TP/SL=38/78
- BTCUSDT [dev] decisions=5664 enter=116 timeout=27 busy=26 closed=63 win=36.5% netR=-31.740 grossR=11.831 feeR=43.571 avgR=-0.504 maxDD=-38.41 TP/SL=23/40
- BTCUSDT [val] decisions=3053 enter=114 timeout=30 busy=31 closed=53 win=28.3% netR=-33.524 grossR=-8.921 feeR=24.603 avgR=-0.633 maxDD=-39.24 TP/SL=15/38
- XAUTUSDT [full] decisions=8717 enter=166 timeout=37 busy=42 closed=86 win=19.8% netR=-97.361 grossR=-18.159 feeR=79.202 avgR=-1.132 maxDD=-97.36 TP/SL=17/69
- XAUTUSDT [dev] decisions=5664 enter=88 timeout=19 busy=22 closed=47 win=21.3% netR=-51.450 grossR=-5.905 feeR=45.545 avgR=-1.095 maxDD=-51.45 TP/SL=10/37
- XAUTUSDT [val] decisions=3053 enter=78 timeout=18 busy=20 closed=39 win=17.9% netR=-45.910 grossR=-12.254 feeR=33.657 avgR=-1.177 maxDD=-45.91 TP/SL=7/32

| variant | split | symbol | n | win | net R | avg R | gross R | fee R | avgWinR | avgLossR | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_trend_no_bos | dev | BTCUSDT | 63 | 36.5% | -31.740 | -0.504 | 11.831 | 43.571 | 1.65 | -1.74 | -38.41 | 23/40 |
| vp_trend_no_bos | val | BTCUSDT | 53 | 28.3% | -33.524 | -0.633 | -8.921 | 24.603 | 1.40 | -1.43 | -39.24 | 15/38 |
| vp_trend_no_bos | full | BTCUSDT | 116 | 32.8% | -65.264 | -0.563 | 2.910 | 68.173 | 1.55 | -1.59 | -66.66 | 38/78 |
| vp_trend_no_bos | dev | XAUTUSDT | 47 | 21.3% | -51.450 | -1.095 | -5.905 | 45.545 | 2.32 | -2.02 | -51.45 | 10/37 |
| vp_trend_no_bos | val | XAUTUSDT | 39 | 17.9% | -45.910 | -1.177 | -12.254 | 33.657 | 1.89 | -1.85 | -45.91 | 7/32 |
| vp_trend_no_bos | full | XAUTUSDT | 86 | 19.8% | -97.361 | -1.132 | -18.159 | 79.202 | 2.14 | -1.94 | -97.36 | 17/69 |

### Branch（full）

| variant | symbol | branch | closed | win | net R | gross R | fee R | avg R |
|---|---|---|---:|---:|---:|---:|---:|---:|
| vp_trend_no_bos | BTCUSDT | trend | 116 | 32.8% | -65.264 | 2.910 | 68.173 | -0.563 |
| vp_trend_no_bos | XAUTUSDT | trend | 86 | 19.8% | -97.361 | -18.159 | 79.202 | -1.132 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 2668, 'rr_net_failed': 2245, 'no_trigger': 2069, 'branch_disabled': 1298, 'regime_ambiguous': 1282, 'rr_failed': 1025, 'entry_distance_failed': 979, 'no_regime': 900, 'macro_adx_low': 270}, 'XAUTUSDT': {'risk_gate': 2603, 'rr_net_failed': 2268, 'no_trigger': 2144, 'branch_disabled': 1390, 'regime_ambiguous': 1186, 'entry_distance_failed': 1146, 'no_regime': 944, 'rr_failed': 804, 'macro_adx_low': 276, 'no_target': 8}}

## Variant `vp_trend_patterns_only`

H5 — range off; reversal patterns only (no BOS/CHoCH; pure reaction trigger)

- strategy_hash: `e317f6c1a2f8`

- BTCUSDT [full] decisions=8717 enter=221 timeout=55 busy=54 closed=112 win=32.1% netR=-66.840 grossR=-0.148 feeR=66.692 avgR=-0.597 maxDD=-68.24 TP/SL=36/76
- BTCUSDT [dev] decisions=5664 enter=113 timeout=26 busy=25 closed=62 win=35.5% netR=-34.598 grossR=8.368 feeR=42.966 avgR=-0.558 maxDD=-41.27 TP/SL=22/40
- BTCUSDT [val] decisions=3053 enter=108 timeout=29 busy=29 closed=50 win=28.0% netR=-32.242 grossR=-8.516 feeR=23.725 avgR=-0.645 maxDD=-37.96 TP/SL=14/36
- XAUTUSDT [full] decisions=8717 enter=154 timeout=35 busy=38 closed=80 win=20.0% netR=-88.402 grossR=-14.505 feeR=73.897 avgR=-1.105 maxDD=-88.40 TP/SL=16/64
- XAUTUSDT [dev] decisions=5664 enter=80 timeout=18 busy=20 closed=42 win=23.8% netR=-41.435 grossR=-0.271 feeR=41.164 avgR=-0.987 maxDD=-41.44 TP/SL=10/32
- XAUTUSDT [val] decisions=3053 enter=74 timeout=17 busy=18 closed=38 win=15.8% netR=-46.967 grossR=-14.234 feeR=32.733 avgR=-1.236 maxDD=-46.97 TP/SL=6/32

| variant | split | symbol | n | win | net R | avg R | gross R | fee R | avgWinR | avgLossR | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_trend_patterns_only | dev | BTCUSDT | 62 | 35.5% | -34.598 | -0.558 | 8.368 | 42.966 | 1.60 | -1.74 | -41.27 | 22/40 |
| vp_trend_patterns_only | val | BTCUSDT | 50 | 28.0% | -32.242 | -0.645 | -8.516 | 23.725 | 1.41 | -1.44 | -37.96 | 14/36 |
| vp_trend_patterns_only | full | BTCUSDT | 112 | 32.1% | -66.840 | -0.597 | -0.148 | 66.692 | 1.52 | -1.60 | -68.24 | 36/76 |
| vp_trend_patterns_only | dev | XAUTUSDT | 42 | 23.8% | -41.435 | -0.987 | -0.271 | 41.164 | 2.37 | -2.04 | -41.44 | 10/32 |
| vp_trend_patterns_only | val | XAUTUSDT | 38 | 15.8% | -46.967 | -1.236 | -14.234 | 32.733 | 2.00 | -1.84 | -46.97 | 6/32 |
| vp_trend_patterns_only | full | XAUTUSDT | 80 | 20.0% | -88.402 | -1.105 | -14.505 | 73.897 | 2.23 | -1.94 | -88.40 | 16/64 |

### Branch（full）

| variant | symbol | branch | closed | win | net R | gross R | fee R | avg R |
|---|---|---|---:|---:|---:|---:|---:|---:|
| vp_trend_patterns_only | BTCUSDT | trend | 112 | 32.1% | -66.840 | -0.148 | 66.692 | -0.597 |
| vp_trend_patterns_only | XAUTUSDT | trend | 80 | 20.0% | -88.402 | -14.505 | 73.897 | -1.105 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 2521, 'no_trigger': 2225, 'rr_net_failed': 2128, 'branch_disabled': 1298, 'regime_ambiguous': 1282, 'rr_failed': 969, 'entry_distance_failed': 917, 'no_regime': 900, 'macro_adx_low': 270}, 'XAUTUSDT': {'risk_gate': 2483, 'no_trigger': 2276, 'rr_net_failed': 2164, 'branch_disabled': 1390, 'regime_ambiguous': 1186, 'entry_distance_failed': 1091, 'no_regime': 944, 'rr_failed': 763, 'macro_adx_low': 276, 'no_target': 8}}


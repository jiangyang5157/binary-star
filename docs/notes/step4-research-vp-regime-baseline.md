# Step4 research run（0 LLM）

> variants=`config/research/step4/vp_regime_baseline.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['BTCUSDT', 'XAUTUSDT']; observations={'BTCUSDT': 8717, 'XAUTUSDT': 8717}; read_mode=none; fixed SL/TP; elapsed=13.6s.

## Variant `vp_regime_base`

New-root baseline, current vp_regime defaults, read_mode=none

- strategy_hash: `4600a8da95b7`

- BTCUSDT [full] decisions=8717 enter=296 timeout=70 busy=85 closed=141 win=28.4% netR=-100.808 grossR=-14.584 feeR=86.224 avgR=-0.715 maxDD=-102.20 TP/SL=40/101
- BTCUSDT [dev] decisions=5664 enter=148 timeout=33 busy=40 closed=75 win=32.0% netR=-52.317 grossR=3.329 feeR=55.646 avgR=-0.698 maxDD=-60.49 TP/SL=24/51
- BTCUSDT [val] decisions=3053 enter=148 timeout=37 busy=45 closed=66 win=24.2% netR=-48.491 grossR=-17.913 feeR=30.578 avgR=-0.735 maxDD=-52.44 TP/SL=16/50
- XAUTUSDT [full] decisions=8717 enter=220 timeout=39 busy=71 closed=109 win=17.4% netR=-131.259 grossR=-28.589 feeR=102.670 avgR=-1.204 maxDD=-131.26 TP/SL=19/90
- XAUTUSDT [dev] decisions=5664 enter=112 timeout=20 busy=33 closed=59 win=20.3% netR=-63.730 grossR=-5.410 feeR=58.319 avgR=-1.080 maxDD=-63.73 TP/SL=12/47
- XAUTUSDT [val] decisions=3053 enter=108 timeout=19 busy=38 closed=50 win=14.0% netR=-67.530 grossR=-23.179 feeR=44.351 avgR=-1.351 maxDD=-67.53 TP/SL=7/43

| variant | split | symbol | n | win | net R | avg R | gross R | fee R | avgWinR | avgLossR | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_regime_base | dev | BTCUSDT | 75 | 32.0% | -52.317 | -0.698 | 3.329 | 55.646 | 1.66 | -1.81 | -60.49 | 24/51 |
| vp_regime_base | val | BTCUSDT | 66 | 24.2% | -48.491 | -0.735 | -17.913 | 30.578 | 1.45 | -1.43 | -52.44 | 16/50 |
| vp_regime_base | full | BTCUSDT | 141 | 28.4% | -100.808 | -0.715 | -14.584 | 86.224 | 1.57 | -1.62 | -102.20 | 40/101 |
| vp_regime_base | dev | XAUTUSDT | 59 | 20.3% | -63.730 | -1.080 | -5.410 | 58.319 | 2.68 | -2.04 | -63.73 | 12/47 |
| vp_regime_base | val | XAUTUSDT | 50 | 14.0% | -67.530 | -1.351 | -23.179 | 44.351 | 1.98 | -1.89 | -67.53 | 7/43 |
| vp_regime_base | full | XAUTUSDT | 109 | 17.4% | -131.259 | -1.204 | -28.589 | 102.670 | 2.42 | -1.97 | -131.26 | 19/90 |

### Branch（full）

| variant | symbol | branch | closed | win | net R | gross R | fee R | avg R |
|---|---|---|---:|---:|---:|---:|---:|---:|
| vp_regime_base | BTCUSDT | trend | 135 | 29.6% | -89.182 | -8.584 | 80.598 | -0.661 |
| vp_regime_base | BTCUSDT | range | 6 | 0.0% | -11.627 | -6.000 | 5.627 | -1.938 |
| vp_regime_base | XAUTUSDT | trend | 101 | 18.8% | -110.859 | -20.589 | 90.270 | -1.098 |
| vp_regime_base | XAUTUSDT | range | 8 | 0.0% | -20.400 | -8.000 | 12.400 | -2.550 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 2900, 'rr_net_failed': 2426, 'no_trigger': 1794, 'regime_ambiguous': 1282, 'rr_failed': 1116, 'entry_distance_failed': 1077, 'no_regime': 900, 'not_at_edge': 846, 'outside_va': 429, 'macro_adx_low': 270}, 'XAUTUSDT': {'risk_gate': 2854, 'rr_net_failed': 2457, 'no_trigger': 1861, 'entry_distance_failed': 1265, 'regime_ambiguous': 1186, 'not_at_edge': 1022, 'no_regime': 944, 'rr_failed': 878, 'outside_va': 346, 'macro_adx_low': 276}}


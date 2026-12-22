# Hard Gate — btc-breakout-ma2slope-asia-n20-atr60-vr12-s5-t8

- verdict: **REJECT**
- symbol: BTCUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53939

| metric | standard | no-timeout |
|---|---:|---:|
| n | 114 | 61 |
| net_r | -6.981 | 61.167 |
| net_r_before_interest | -3.808 | 67.705 |
| avg_r | -0.061 | 1.003 |
| win_rate | 0.2632 | 0.2459 |
| pf | 0.95568632884463 | 2.3590176629900106 |
| max_dd_r | -20.87295435332846 | -6.433415562967131 |
| timeout_n | 35 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.3594 | 0.176 |
| quarter_ratio | 0.5 | 0.75 |
| interest_drag_r | 3.174 | 6.538 |

## Criteria

| criterion | pass |
|---|---|
| no_timeout_net_r>0 | ✅ |
| standard_net_r>0 | ❌ |
| n>=min_n | ✅ |
| bootstrap_p05>min | ✅ |
| quarter_positive_ratio>=min | ✅ |
| tp_exceedance==0 | ✅ |
| sl_exceedance==0 | ✅ |
| interest:net_r>0 | ✅ |

## Reject reasons

- standard_net_r>0

_Research hard gate; no LLM; no live; deterministic. Interest is a sensitivity estimate, not booked PnL._

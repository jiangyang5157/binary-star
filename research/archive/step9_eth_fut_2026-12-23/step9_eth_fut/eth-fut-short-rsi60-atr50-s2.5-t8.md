# Hard Gate — eth-fut-short-rsi60-atr50-s2.5-t8

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 42586

| metric | standard | no-timeout |
|---|---:|---:|
| n | 156 | 105 |
| net_r | 20.069 | 44.001 |
| net_r_before_interest | 22.851 | 47.735 |
| avg_r | 0.129 | 0.419 |
| win_rate | 0.2244 | 0.181 |
| pf | 1.1706966627386257 | 1.4975914877204477 |
| max_dd_r | -21.833429875782628 | -16.768775606816504 |
| timeout_n | 22 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.2096 | -0.1373 |
| quarter_ratio | 0.625 | 0.625 |
| interest_drag_r | 2.782 | 3.734 |

## Criteria

| criterion | pass |
|---|---|
| no_timeout_net_r>0 | ✅ |
| standard_net_r>0 | ✅ |
| n>=min_n | ✅ |
| bootstrap_p05>min | ❌ |
| quarter_positive_ratio>=min | ✅ |
| tp_exceedance==0 | ✅ |
| sl_exceedance==0 | ✅ |
| interest:net_r>0 | ✅ |

## Reject reasons

- bootstrap_p05>min

_Research hard gate; no LLM; no live; deterministic. Interest is a sensitivity estimate, not booked PnL._

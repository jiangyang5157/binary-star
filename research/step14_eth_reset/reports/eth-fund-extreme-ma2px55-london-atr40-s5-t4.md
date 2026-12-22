# Hard Gate — eth-fund-extreme-ma2px55-london-atr40-s5-t4

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53950

| metric | standard | no-timeout |
|---|---:|---:|
| n | 74 | 55 |
| net_r | 16.885 | 13.205 |
| net_r_before_interest | 18.225 | 15.452 |
| avg_r | 0.228 | 0.24 |
| win_rate | 0.3784 | 0.2727 |
| pf | 1.418332020899967 | 1.363809458955402 |
| max_dd_r | -11.508862423604171 | -8.393392195698082 |
| timeout_n | 26 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.1116 | -0.204 |
| quarter_ratio | 0.875 | 0.625 |
| interest_drag_r | 1.34 | 2.247 |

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

# Hard Gate — eth-short-s4.5-t4-atr60-rsi60

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 31960

| metric | standard | no-timeout |
|---|---:|---:|
| n | 100 | 70 |
| net_r | 15.792 | 23.429 |
| net_r_before_interest | 17.542 | 25.564 |
| avg_r | 0.158 | 0.335 |
| win_rate | 0.38 | 0.2857 |
| pf | 1.281730914404639 | 1.4810690869441636 |
| max_dd_r | -11.982968626476769 | -11.844906633940049 |
| timeout_n | 30 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.1149 | -0.0941 |
| quarter_ratio | 0.75 | 0.75 |
| interest_drag_r | 1.75 | 2.134 |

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

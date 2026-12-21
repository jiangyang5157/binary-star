# Hard Gate — eth-fut-v2-bear_stack-rsi50-atr40-s4-t4-b11

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 42591

| metric | standard | no-timeout |
|---|---:|---:|
| n | 151 | 91 |
| net_r | -5.634 | 27.339 |
| net_r_before_interest | -3.082 | 30.325 |
| avg_r | -0.037 | 0.3 |
| win_rate | 0.3046 | 0.2857 |
| pf | 0.9713833423738907 | 1.4336495429630873 |
| max_dd_r | -17.519949327560735 | -11.705735803460286 |
| timeout_n | 33 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.2674 | -0.0732 |
| quarter_ratio | 0.375 | 0.75 |
| interest_drag_r | 2.552 | 2.985 |

## Criteria

| criterion | pass |
|---|---|
| no_timeout_net_r>0 | ✅ |
| standard_net_r>0 | ❌ |
| n>=min_n | ✅ |
| bootstrap_p05>min | ❌ |
| quarter_positive_ratio>=min | ✅ |
| tp_exceedance==0 | ✅ |
| sl_exceedance==0 | ✅ |
| interest:net_r>0 | ✅ |

## Reject reasons

- standard_net_r>0
- bootstrap_p05>min

_Research hard gate; no LLM; no live; deterministic. Interest is a sensitivity estimate, not booked PnL._

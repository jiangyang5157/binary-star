# Hard Gate — eth-short-s5-t4-atr50-rsi60

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 31958

| metric | standard | no-timeout |
|---|---:|---:|
| n | 108 | 63 |
| net_r | 20.156 | 15.438 |
| net_r_before_interest | 22.035 | 17.783 |
| avg_r | 0.187 | 0.245 |
| win_rate | 0.3981 | 0.2698 |
| pf | 1.3496248922958456 | 1.3619300165897912 |
| max_dd_r | -11.064309959126387 | -10.866525311613527 |
| timeout_n | 36 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.0904 | -0.2183 |
| quarter_ratio | 0.75 | 0.625 |
| interest_drag_r | 1.879 | 2.344 |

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

# Hard Gate — eth-fut-short-rsi60-atr60-s3.5-t8

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 42589

| metric | standard | no-timeout |
|---|---:|---:|
| n | 108 | 55 |
| net_r | 13.16 | 8.622 |
| net_r_before_interest | 15.185 | 11.454 |
| avg_r | 0.122 | 0.157 |
| win_rate | 0.3056 | 0.1455 |
| pf | 1.1901060517846076 | 1.2252013828202655 |
| max_dd_r | -15.224063171358923 | -17.140499657320877 |
| timeout_n | 30 | 0 |
| tp_fail | 1 | 1 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.2163 | -0.4809 |
| quarter_ratio | 0.625 | 0.5 |
| interest_drag_r | 2.025 | 2.832 |

## Criteria

| criterion | pass |
|---|---|
| no_timeout_net_r>0 | ✅ |
| standard_net_r>0 | ✅ |
| n>=min_n | ✅ |
| bootstrap_p05>min | ❌ |
| quarter_positive_ratio>=min | ✅ |
| tp_exceedance==0 | ❌ |
| sl_exceedance==0 | ✅ |
| interest:net_r>0 | ✅ |

## Reject reasons

- bootstrap_p05>min
- tp_exceedance==0

_Research hard gate; no LLM; no live; deterministic. Interest is a sensitivity estimate, not booked PnL._

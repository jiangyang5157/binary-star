# Hard Gate — btc-pdva-ma2px55-nyoverlap-atr30-s3.5-t4.0

- verdict: **PASS**
- symbol: BTCUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53947

| metric | standard | no-timeout |
|---|---:|---:|
| n | 35 | 34 |
| net_r | 15.991 | 20.15 |
| net_r_before_interest | 17.103 | 21.697 |
| avg_r | 0.457 | 0.593 |
| win_rate | 0.4857 | 0.3529 |
| pf | 1.9441354664975206 | 1.8881323427877916 |
| max_dd_r | -5.002033584164897 | -5.557575527952107 |
| timeout_n | 15 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.0189 | 0.0038 |
| quarter_ratio | 0.875 | 0.875 |
| interest_drag_r | 1.113 | 1.547 |

## Criteria

| criterion | pass |
|---|---|
| no_timeout_net_r>0 | ✅ |
| standard_net_r>0 | ✅ |
| n>=min_n | ✅ |
| bootstrap_p05>min | ✅ |
| quarter_positive_ratio>=min | ✅ |
| tp_exceedance==0 | ✅ |
| sl_exceedance==0 | ✅ |
| interest:net_r>0 | ✅ |

## Reject reasons

- none

_Research hard gate; no LLM; no live; deterministic. Interest is a sensitivity estimate, not booked PnL._

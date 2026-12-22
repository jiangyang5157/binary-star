# Hard Gate — btc-pdva-ma2px55-nyoverlap-atr50-s3.5-t4.0

- verdict: **PASS**
- symbol: BTCUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53946

| metric | standard | no-timeout |
|---|---:|---:|
| n | 33 | 32 |
| net_r | 16.194 | 22.594 |
| net_r_before_interest | 17.219 | 24.101 |
| avg_r | 0.491 | 0.706 |
| win_rate | 0.4848 | 0.375 |
| pf | 2.0188459135433146 | 2.090380460734775 |
| max_dd_r | -4.458453459143618 | -5.557575527952107 |
| timeout_n | 14 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.0022 | 0.0839 |
| quarter_ratio | 0.875 | 1.0 |
| interest_drag_r | 1.025 | 1.507 |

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

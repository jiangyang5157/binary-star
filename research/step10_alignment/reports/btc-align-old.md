# Hard Gate — btc-align-old

- verdict: **PASS**
- symbol: BTCUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53929

| metric | standard | no-timeout |
|---|---:|---:|
| n | 50 | 50 |
| net_r | 37.566 | 36.58 |
| net_r_before_interest | 39.241 | 38.551 |
| avg_r | 0.751 | 0.732 |
| win_rate | 0.32 | 0.3 |
| pf | 1.9393973617996116 | 1.8726875704947035 |
| max_dd_r | -14.334639269594927 | -14.334639269594927 |
| timeout_n | 3 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | 0.0839 | 0.0461 |
| quarter_ratio | 0.875 | 0.625 |
| interest_drag_r | 1.675 | 1.971 |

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

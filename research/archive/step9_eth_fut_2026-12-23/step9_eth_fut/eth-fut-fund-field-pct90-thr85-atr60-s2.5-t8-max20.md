# Hard Gate — eth-fut-fund-field-pct90-thr85-atr60-s2.5-t8-max20

- verdict: **PASS**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53926

| metric | standard | no-timeout |
|---|---:|---:|
| n | 39 | 31 |
| net_r | 31.975 | 50.775 |
| net_r_before_interest | 33.084 | 52.303 |
| avg_r | 0.82 | 1.638 |
| win_rate | 0.3333 | 0.3226 |
| pf | 2.171590280942554 | 3.202488409001652 |
| max_dd_r | -9.684523903539024 | -4.622482515470427 |
| timeout_n | 8 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | 0.0309 | 0.5057 |
| quarter_ratio | 0.429 | 0.714 |
| interest_drag_r | 1.11 | 1.529 |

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

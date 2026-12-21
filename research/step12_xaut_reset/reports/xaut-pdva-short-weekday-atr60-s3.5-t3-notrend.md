# Hard Gate — xaut-pdva-short-weekday-atr60-s3.5-t3-notrend

- verdict: **PASS**
- symbol: XAUTUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53938

| metric | standard | no-timeout |
|---|---:|---:|
| n | 78 | 60 |
| net_r | 31.704 | 37.526 |
| net_r_before_interest | 35.206 | 41.24 |
| avg_r | 0.406 | 0.625 |
| win_rate | 0.4872 | 0.4833 |
| pf | 1.741635288152674 | 2.1186453366118942 |
| max_dd_r | -11.512242537528262 | -10.554382942043954 |
| timeout_n | 11 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | 0.0727 | 0.2386 |
| quarter_ratio | 1.0 | 1.0 |
| interest_drag_r | 3.503 | 3.715 |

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

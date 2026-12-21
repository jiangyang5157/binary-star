# Hard Gate — eth-short-s5-t4-atr60-rsi65

- verdict: **PASS**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 31968

| metric | standard | no-timeout |
|---|---:|---:|
| n | 71 | 45 |
| net_r | 25.623 | 35.277 |
| net_r_before_interest | 26.952 | 37.417 |
| avg_r | 0.361 | 0.784 |
| win_rate | 0.507 | 0.3778 |
| pf | 1.8103310189925375 | 2.26214522634385 |
| max_dd_r | -8.483677129778405 | -8.438201176294283 |
| timeout_n | 33 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | 0.0529 | 0.2286 |
| quarter_ratio | 0.625 | 0.625 |
| interest_drag_r | 1.328 | 2.14 |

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

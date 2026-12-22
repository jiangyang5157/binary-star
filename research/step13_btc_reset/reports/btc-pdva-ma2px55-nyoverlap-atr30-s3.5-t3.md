# Hard Gate — btc-pdva-ma2px55-nyoverlap-atr30-s3.5-t3

- verdict: **PASS**
- symbol: BTCUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53945

| metric | standard | no-timeout |
|---|---:|---:|
| n | 37 | 36 |
| net_r | 23.261 | 22.321 |
| net_r_before_interest | 24.218 | 23.594 |
| avg_r | 0.629 | 0.62 |
| win_rate | 0.5135 | 0.4444 |
| pf | 2.3501584694960114 | 2.0610189846960076 |
| max_dd_r | -5.0020335841648915 | -5.99615036080953 |
| timeout_n | 10 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | 0.1534 | 0.0689 |
| quarter_ratio | 1.0 | 0.875 |
| interest_drag_r | 0.957 | 1.273 |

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

# Hard Gate — eth-choice-ma2

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53935

| metric | standard | no-timeout |
|---|---:|---:|
| n | 72 | 61 |
| net_r | 36.561 | 43.07 |
| net_r_before_interest | 38.367 | 45.663 |
| avg_r | 0.508 | 0.706 |
| win_rate | 0.3056 | 0.2131 |
| pf | 1.685349442778612 | 1.85278849624898 |
| max_dd_r | -12.408308101465026 | -12.474879572222736 |
| timeout_n | 13 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.0259 | -0.0025 |
| quarter_ratio | 0.5 | 0.625 |
| interest_drag_r | 1.806 | 2.592 |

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

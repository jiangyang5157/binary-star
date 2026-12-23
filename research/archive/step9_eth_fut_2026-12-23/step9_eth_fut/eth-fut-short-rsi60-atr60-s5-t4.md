# Hard Gate — eth-fut-short-rsi60-atr60-s5-t4

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 42588

| metric | standard | no-timeout |
|---|---:|---:|
| n | 93 | 53 |
| net_r | 20.132 | 20.64 |
| net_r_before_interest | 21.761 | 22.879 |
| avg_r | 0.216 | 0.389 |
| win_rate | 0.4301 | 0.3019 |
| pf | 1.4308500247135318 | 1.5846563137161516 |
| max_dd_r | -8.654477635659147 | -7.605080483414252 |
| timeout_n | 36 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.0565 | -0.0808 |
| quarter_ratio | 0.75 | 0.75 |
| interest_drag_r | 1.629 | 2.24 |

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

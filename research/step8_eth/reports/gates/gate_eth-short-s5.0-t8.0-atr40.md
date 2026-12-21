# Hard Gate — eth-short-s5.0-t8.0-atr40

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 31956

| metric | standard | no-timeout |
|---|---:|---:|
| n | 111 | 44 |
| net_r | 20.114 | 31.835 |
| net_r_before_interest | 22.47 | 34.253 |
| avg_r | 0.181 | 0.724 |
| win_rate | 0.3874 | 0.2045 |
| pf | 1.326903290369231 | 1.9252202184980283 |
| max_dd_r | -12.297227636851087 | -8.586077550705138 |
| timeout_n | 46 | 0 |
| tp_fail | 6 | 4 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.1273 | -0.0971 |
| quarter_ratio | 0.875 | 0.714 |
| interest_drag_r | 2.356 | 2.418 |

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

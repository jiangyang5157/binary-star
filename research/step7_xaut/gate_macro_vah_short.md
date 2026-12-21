# Hard Gate — xaut-step7-macro-vah-short

- verdict: **REJECT**
- symbol: XAUTUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: —

| metric | standard | no-timeout |
|---|---:|---:|
| n | 35 | 33 |
| net_r | 10.162 | 13.095 |
| net_r_before_interest | 12.012 | 15.305 |
| avg_r | 0.29 | 0.397 |
| win_rate | 0.4857 | 0.4545 |
| pf | 1.5179297491861983 | 1.637561988515309 |
| max_dd_r | -5.506702863242285 | -5.506702863242287 |
| timeout_n | 7 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.199 | -0.1406 |
| quarter_ratio | 1.0 | 1.0 |
| interest_drag_r | 1.85 | 2.209 |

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

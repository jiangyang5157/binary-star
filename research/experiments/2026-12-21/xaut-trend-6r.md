# Hard Gate — xaut-trend-6r

- verdict: **REJECT**
- symbol: XAUTUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 31691

| metric | standard | no-timeout |
|---|---:|---:|
| n | 53 | 27 |
| net_r | 14.126 | 8.661 |
| net_r_before_interest | 17.299 | 12.317 |
| avg_r | 0.267 | 0.321 |
| win_rate | 0.3774 | 0.2593 |
| pf | 1.4860649207168346 | 1.5028617223295722 |
| max_dd_r | -12.1993470217635 | -9.535531684565916 |
| timeout_n | 18 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.2276 | -0.5712 |
| quarter_ratio | 1.0 | 1.0 |
| interest_drag_r | 3.173 | 3.657 |

## Criteria

| criterion | pass |
|---|---|
| no_timeout_net_r>0 | ✅ |
| standard_net_r>0 | ✅ |
| n>=min_n | ❌ |
| bootstrap_p05>min | ❌ |
| quarter_positive_ratio>=min | ✅ |
| tp_exceedance==0 | ✅ |
| sl_exceedance==0 | ✅ |
| interest:net_r>0 | ✅ |

## Reject reasons

- n>=min_n
- bootstrap_p05>min

_Research hard gate; no LLM; no live; deterministic. Interest is a sensitivity estimate, not booked PnL._

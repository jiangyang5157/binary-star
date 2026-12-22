# Hard Gate — sol-breakout-short-ma3slope-nyoverlap-n20-atr40-vr12-s3-t4

- verdict: **REJECT**
- symbol: SOLUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53954

| metric | standard | no-timeout |
|---|---:|---:|
| n | 106 | 103 |
| net_r | 17.435 | 21.849 |
| net_r_before_interest | 19.051 | 23.678 |
| avg_r | 0.164 | 0.212 |
| win_rate | 0.3302 | 0.2718 |
| pf | 1.2500277141512857 | 1.291952273928883 |
| max_dd_r | -15.188851167101502 | -18.49330868099302 |
| timeout_n | 15 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.1623 | -0.1603 |
| quarter_ratio | 0.556 | 0.556 |
| interest_drag_r | 1.615 | 1.829 |

## Criteria

| criterion | pass |
|---|---|
| no_timeout_net_r>0 | ✅ |
| standard_net_r>0 | ✅ |
| n>=min_n | ✅ |
| bootstrap_p05>min | ❌ |
| quarter_positive_ratio>=min | ✅ |
| tp_exceedance==0 | ❌ |
| sl_exceedance==0 | ❌ |
| interest:net_r>0 | ✅ |

## Reject reasons

- bootstrap_p05>min
- tp_exceedance==0
- sl_exceedance==0

_Research hard gate; no LLM; no live; deterministic. Interest is a sensitivity estimate, not booked PnL._

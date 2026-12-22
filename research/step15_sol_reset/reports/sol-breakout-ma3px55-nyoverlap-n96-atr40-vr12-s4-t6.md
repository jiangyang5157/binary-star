# Hard Gate — sol-breakout-ma3px55-nyoverlap-n96-atr40-vr12-s4-t6

- verdict: **REJECT**
- symbol: SOLUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53952

| metric | standard | no-timeout |
|---|---:|---:|
| n | 138 | 81 |
| net_r | 5.103 | 39.91 |
| net_r_before_interest | 7.229 | 43.379 |
| avg_r | 0.037 | 0.493 |
| win_rate | 0.3116 | 0.2346 |
| pf | 1.0727129467704342 | 1.6623776272755157 |
| max_dd_r | -15.345720757073702 | -11.372649315570726 |
| timeout_n | 37 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.2209 | -0.0069 |
| quarter_ratio | 0.444 | 0.778 |
| interest_drag_r | 2.126 | 3.469 |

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

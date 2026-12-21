# Hard Gate — eth-long-brk-n96-atr60-s3.5-t8

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 41944

| metric | standard | no-timeout |
|---|---:|---:|
| n | 186 | 118 |
| net_r | -26.149 | -6.459 |
| net_r_before_interest | -22.816 | -1.75 |
| avg_r | -0.141 | -0.055 |
| win_rate | 0.2366 | 0.1186 |
| pf | 0.8503062788782191 | 0.9844565419648985 |
| max_dd_r | -30.48072327078424 | -21.950716575097147 |
| timeout_n | 40 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.3788 | -0.4978 |
| quarter_ratio | 0.5 | 0.5 |
| interest_drag_r | 3.332 | 4.708 |

## Criteria

| criterion | pass |
|---|---|
| no_timeout_net_r>0 | ❌ |
| standard_net_r>0 | ❌ |
| n>=min_n | ✅ |
| bootstrap_p05>min | ❌ |
| quarter_positive_ratio>=min | ✅ |
| tp_exceedance==0 | ✅ |
| sl_exceedance==0 | ✅ |
| interest:net_r>0 | ❌ |

## Reject reasons

- no_timeout_net_r>0
- standard_net_r>0
- bootstrap_p05>min
- interest:net_r>0

_Research hard gate; no LLM; no live; deterministic. Interest is a sensitivity estimate, not booked PnL._

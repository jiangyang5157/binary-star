# Hard Gate — xaut-breakout-ma3px55-london-atr20-s5-t8-n20

- verdict: **REJECT**
- symbol: XAUTUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53936

| metric | standard | no-timeout |
|---|---:|---:|
| n | 80 | 33 |
| net_r | -16.523 | 10.162 |
| net_r_before_interest | -12.029 | 15.082 |
| avg_r | -0.207 | 0.308 |
| win_rate | 0.3125 | 0.1818 |
| pf | 0.7984501396935076 | 1.4890315344497622 |
| max_dd_r | -16.53096646450318 | -11.588945941654526 |
| timeout_n | 29 | 0 |
| tp_fail | 2 | 1 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.5183 | -0.5006 |
| quarter_ratio | 0.333 | 0.333 |
| interest_drag_r | 4.494 | 4.92 |

## Criteria

| criterion | pass |
|---|---|
| no_timeout_net_r>0 | ✅ |
| standard_net_r>0 | ❌ |
| n>=min_n | ✅ |
| bootstrap_p05>min | ❌ |
| quarter_positive_ratio>=min | ❌ |
| tp_exceedance==0 | ❌ |
| sl_exceedance==0 | ✅ |
| interest:net_r>0 | ✅ |

## Reject reasons

- standard_net_r>0
- bootstrap_p05>min
- quarter_positive_ratio>=min
- tp_exceedance==0

_Research hard gate; no LLM; no live; deterministic. Interest is a sensitivity estimate, not booked PnL._

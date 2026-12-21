# Hard Gate — xaut-breakout-ma3px55-london-atr20-s5-t8-n20-openhr

- verdict: **REJECT**
- symbol: XAUTUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53937

| metric | standard | no-timeout |
|---|---:|---:|
| n | 79 | 31 |
| net_r | -16.758 | 20.974 |
| net_r_before_interest | -12.299 | 25.992 |
| avg_r | -0.212 | 0.677 |
| win_rate | 0.3165 | 0.2258 |
| pf | 0.7882227024852266 | 1.9465411820022607 |
| max_dd_r | -16.273696045271205 | -11.588945941654526 |
| timeout_n | 30 | 0 |
| tp_fail | 2 | 1 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.5186 | -0.3961 |
| quarter_ratio | 0.333 | 0.667 |
| interest_drag_r | 4.459 | 5.018 |

## Criteria

| criterion | pass |
|---|---|
| no_timeout_net_r>0 | ✅ |
| standard_net_r>0 | ❌ |
| n>=min_n | ✅ |
| bootstrap_p05>min | ❌ |
| quarter_positive_ratio>=min | ✅ |
| tp_exceedance==0 | ❌ |
| sl_exceedance==0 | ✅ |
| interest:net_r>0 | ✅ |

## Reject reasons

- standard_net_r>0
- bootstrap_p05>min
- tp_exceedance==0

_Research hard gate; no LLM; no live; deterministic. Interest is a sensitivity estimate, not booked PnL._

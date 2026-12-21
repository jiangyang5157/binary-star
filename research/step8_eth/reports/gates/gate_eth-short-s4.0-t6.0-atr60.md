# Hard Gate — eth-short-s4.0-t6.0-atr60

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 31957

| metric | standard | no-timeout |
|---|---:|---:|
| n | 103 | 58 |
| net_r | 14.677 | 26.013 |
| net_r_before_interest | 16.552 | 28.693 |
| avg_r | 0.142 | 0.448 |
| win_rate | 0.3398 | 0.2241 |
| pf | 1.2334099970290968 | 1.5936481312247317 |
| max_dd_r | -18.84195385044736 | -13.314322458977898 |
| timeout_n | 29 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.1827 | -0.149 |
| quarter_ratio | 0.625 | 0.75 |
| interest_drag_r | 1.875 | 2.681 |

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

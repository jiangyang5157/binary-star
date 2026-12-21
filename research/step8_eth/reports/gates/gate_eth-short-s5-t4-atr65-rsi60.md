# Hard Gate — eth-short-s5-t4-atr65-rsi60

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 31962

| metric | standard | no-timeout |
|---|---:|---:|
| n | 86 | 50 |
| net_r | 15.49 | 19.967 |
| net_r_before_interest | 16.992 | 22.101 |
| avg_r | 0.18 | 0.399 |
| win_rate | 0.4186 | 0.3 |
| pf | 1.3631392531863666 | 1.596802455384625 |
| max_dd_r | -8.97503712679603 | -9.763360267000529 |
| timeout_n | 35 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.1051 | -0.1032 |
| quarter_ratio | 0.75 | 0.75 |
| interest_drag_r | 1.502 | 2.134 |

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

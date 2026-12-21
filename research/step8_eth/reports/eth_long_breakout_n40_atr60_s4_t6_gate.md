# Hard Gate — eth-long-brk-n40-atr60-s4-t6

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 41943

| metric | standard | no-timeout |
|---|---:|---:|
| n | 243 | 123 |
| net_r | -29.364 | -10.7 |
| net_r_before_interest | -25.032 | -5.843 |
| avg_r | -0.121 | -0.087 |
| win_rate | 0.2716 | 0.1463 |
| pf | 0.8631089139402925 | 0.9481333791978189 |
| max_dd_r | -34.17461571923424 | -28.430505971551746 |
| timeout_n | 63 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.3101 | -0.4326 |
| quarter_ratio | 0.5 | 0.5 |
| interest_drag_r | 4.332 | 4.857 |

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

# Hard Gate — btc-pdva-ma2px55-weekday-atr60-s2.5-t2

- verdict: **REJECT**
- symbol: BTCUSDT · standard=72.0h · borrow_apr=0.0 (interest excluded by default)
- n_trials after: 53965

| metric | standard | no-timeout |
|---|---:|---:|
| n | 71 | 70 |
| net_r | 5.843 | 8.168 |
| avg_r | 0.082 | 0.117 |
| win_rate | 0.4225 | 0.4286 |
| pf | 1.1281846685184527 | 1.1780465367765882 |
| max_dd_r | -9.439638084440269 | -9.409493978875823 |
| timeout_n | 4 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.2025 | -0.178 |
| quarter_ratio | 0.444 | 0.556 |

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

## Reject reasons

- bootstrap_p05>min

_Research hard gate; no LLM; no live; deterministic. Interest is excluded by default; `--borrow-apr` is an optional sensitivity stress, not booked PnL._

# Hard Gate — btc-pdva-none-asia-atr60-s5-t4

- verdict: **REJECT**
- symbol: BTCUSDT · standard=72.0h · borrow_apr=0.0 (interest excluded by default)
- n_trials after: 53963

| metric | standard | no-timeout |
|---|---:|---:|
| n | 145 | 65 |
| net_r | 12.411 | 14.368 |
| avg_r | 0.086 | 0.221 |
| win_rate | 0.4276 | 0.2615 |
| pf | 1.1427287649841438 | 1.2780829852270965 |
| max_dd_r | -10.316690899505131 | -8.514314057581126 |
| timeout_n | 56 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.1217 | -0.2376 |
| quarter_ratio | 0.667 | 0.571 |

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

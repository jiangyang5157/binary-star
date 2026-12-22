# Hard Gate — btc-pdva-ma2px55-all-atr60-s2.5-t2

- verdict: **REJECT**
- symbol: BTCUSDT · standard=72.0h · borrow_apr=0.0 (interest excluded by default)
- n_trials after: 53964

| metric | standard | no-timeout |
|---|---:|---:|
| n | 90 | 88 |
| net_r | 11.265 | 11.88 |
| avg_r | 0.125 | 0.135 |
| win_rate | 0.4444 | 0.4432 |
| pf | 1.1992629267290855 | 1.2090647205678982 |
| max_dd_r | -14.200796722290034 | -14.867627209359918 |
| timeout_n | 4 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.1046 | -0.1105 |
| quarter_ratio | 0.667 | 0.667 |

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

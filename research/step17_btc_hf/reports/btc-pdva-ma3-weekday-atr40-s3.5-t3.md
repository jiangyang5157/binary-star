# Hard Gate — btc-pdva-ma3-weekday-atr40-s3.5-t3

- verdict: **REJECT**
- symbol: BTCUSDT · standard=72.0h · borrow_apr=0.0 (interest excluded by default)
- n_trials after: 53962

| metric | standard | no-timeout |
|---|---:|---:|
| n | 72 | 68 |
| net_r | 13.623 | 10.906 |
| avg_r | 0.189 | 0.16 |
| win_rate | 0.3889 | 0.3235 |
| pf | 1.2786938826850045 | 1.2106729331527388 |
| max_dd_r | -13.888836100891735 | -16.038650557794067 |
| timeout_n | 10 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.1507 | -0.1958 |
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

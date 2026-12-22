# Hard Gate — btc-pdva-none-nyoverlap-atr60-s3.5-t3

- verdict: **REJECT**
- symbol: BTCUSDT · standard=72.0h · borrow_apr=0.0 (interest excluded by default)
- n_trials after: 53966

| metric | standard | no-timeout |
|---|---:|---:|
| n | 172 | 145 |
| net_r | 0.749 | 17.506 |
| avg_r | 0.004 | 0.121 |
| win_rate | 0.3547 | 0.3103 |
| pf | 1.006419981728448 | 1.1570674777571077 |
| max_dd_r | -24.898325773874742 | -22.64681736464646 |
| timeout_n | 39 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.1932 | -0.1263 |
| quarter_ratio | 0.5 | 0.5 |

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

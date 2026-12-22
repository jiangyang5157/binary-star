# Hard Gate — btc-hf-short-48low-weekday-s3-t4

- verdict: **REJECT**
- symbol: BTCUSDT · standard=72.0h · borrow_apr=0.0 (interest excluded by default)
- n_trials after: 53960

| metric | standard | no-timeout |
|---|---:|---:|
| n | 340 | 279 |
| net_r | -7.56 | -1.815 |
| avg_r | -0.022 | -0.007 |
| win_rate | 0.2735 | 0.233 |
| pf | 0.9731902010189335 | 0.9926767358990561 |
| max_dd_r | -48.85389792402072 | -45.138133014872274 |
| timeout_n | 39 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.2017 | -0.2126 |
| quarter_ratio | 0.333 | 0.333 |

## Criteria

| criterion | pass |
|---|---|
| no_timeout_net_r>0 | ❌ |
| standard_net_r>0 | ❌ |
| n>=min_n | ✅ |
| bootstrap_p05>min | ❌ |
| quarter_positive_ratio>=min | ❌ |
| tp_exceedance==0 | ✅ |
| sl_exceedance==0 | ✅ |

## Reject reasons

- no_timeout_net_r>0
- standard_net_r>0
- bootstrap_p05>min
- quarter_positive_ratio>=min

_Research hard gate; no LLM; no live; deterministic. Interest is excluded by default; `--borrow-apr` is an optional sensitivity stress, not booked PnL._

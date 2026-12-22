# Hard Gate — xaut-pdva-short-weekday-atr60-s3.5-t3-notrend-apr0

- verdict: **PASS**
- symbol: XAUTUSDT · standard=72.0h · borrow_apr=0.0 (interest excluded by default)
- n_trials after: 53957

| metric | standard | no-timeout |
|---|---:|---:|
| n | 79 | 60 |
| net_r | 37.867 | 41.24 |
| avg_r | 0.479 | 0.687 |
| win_rate | 0.4937 | 0.4833 |
| pf | 1.797679785602831 | 2.1186453366118942 |
| max_dd_r | -11.512242537528262 | -10.554382942043954 |
| timeout_n | 11 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | 0.1375 | 0.2954 |
| quarter_ratio | 1.0 | 1.0 |

## Criteria

| criterion | pass |
|---|---|
| no_timeout_net_r>0 | ✅ |
| standard_net_r>0 | ✅ |
| n>=min_n | ✅ |
| bootstrap_p05>min | ✅ |
| quarter_positive_ratio>=min | ✅ |
| tp_exceedance==0 | ✅ |
| sl_exceedance==0 | ✅ |

## Reject reasons

- none

_Research hard gate; no LLM; no live; deterministic. Interest is excluded by default; `--borrow-apr` is an optional sensitivity stress, not booked PnL._

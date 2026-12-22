# Hard Gate — btc-hf-short-asia-16low-atr20-vr12-s3-t4

- verdict: **REJECT**
- symbol: BTCUSDT · standard=72.0h · borrow_apr=0.0 (interest excluded by default)
- n_trials after: 53961

| metric | standard | no-timeout |
|---|---:|---:|
| n | 212 | 201 |
| net_r | 19.302 | 20.644 |
| avg_r | 0.091 | 0.103 |
| win_rate | 0.2736 | 0.2587 |
| pf | 1.1084834829653465 | 1.1177365305590778 |
| max_dd_r | -24.12294301067769 | -24.48539283860703 |
| timeout_n | 14 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.1409 | -0.1434 |
| quarter_ratio | 0.625 | 0.625 |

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

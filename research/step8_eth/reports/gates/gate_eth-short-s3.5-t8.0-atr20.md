# Hard Gate — eth-short-s3.5-t8.0-atr20

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 31955

| metric | standard | no-timeout |
|---|---:|---:|
| n | 163 | 97 |
| net_r | -9.572 | 14.201 |
| net_r_before_interest | -6.304 | 17.904 |
| avg_r | -0.059 | 0.146 |
| win_rate | 0.227 | 0.1443 |
| pf | 0.9541765723181392 | 1.193721073846254 |
| max_dd_r | -24.314037662279603 | -25.083985073354075 |
| timeout_n | 32 | 0 |
| tp_fail | 1 | 1 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.3557 | -0.3202 |
| quarter_ratio | 0.5 | 0.5 |
| interest_drag_r | 3.268 | 3.703 |

## Criteria

| criterion | pass |
|---|---|
| no_timeout_net_r>0 | ✅ |
| standard_net_r>0 | ❌ |
| n>=min_n | ✅ |
| bootstrap_p05>min | ❌ |
| quarter_positive_ratio>=min | ✅ |
| tp_exceedance==0 | ❌ |
| sl_exceedance==0 | ✅ |
| interest:net_r>0 | ✅ |

## Reject reasons

- standard_net_r>0
- bootstrap_p05>min
- tp_exceedance==0

_Research hard gate; no LLM; no live; deterministic. Interest is a sensitivity estimate, not booked PnL._

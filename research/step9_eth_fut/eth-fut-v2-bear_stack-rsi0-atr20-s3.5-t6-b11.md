# Hard Gate — eth-fut-v2-bear_stack-rsi0-atr20-s3.5-t6-b11

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 42590

| metric | standard | no-timeout |
|---|---:|---:|
| n | 192 | 85 |
| net_r | -6.815 | 42.104 |
| net_r_before_interest | -3.196 | 45.366 |
| avg_r | -0.035 | 0.495 |
| win_rate | 0.2865 | 0.2353 |
| pf | 0.9779446990842237 | 1.6498182798311698 |
| max_dd_r | -29.13828233571634 | -15.767675069096633 |
| timeout_n | 46 | 0 |
| tp_fail | 1 | 1 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.2748 | -0.0219 |
| quarter_ratio | 0.5 | 0.714 |
| interest_drag_r | 3.619 | 3.263 |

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

# Research audit（one-position / explicit timeout）

- symbol: `ETHUSDT`
- config: `research/step9_eth_fut/configs/eth_funding_short.yaml` · sequence: `research/step9_eth_fut/strategies/eth_funding_short.py:eth_funding_short`
- data root: `data_15m_eth_fut` · timeout: **0.0h** (disabled)
- semantics: market/limit via `simulate_selected`; one-position/busy; fee/slippage from cost model; fixed SL/TP; timeout exit at first open after deadline; **research only**

## Summary

| split | enter | busy | filled | net R | avg R | win | PF | maxDD R | worst | TP/SL/TO | pending timeout | open_end | fee R | gross R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|
| dev | 553 | 527 | 26 | 31.515 | 1.212 | 26.9% | 2.44 | -8.39 | -1.30 | 7/19/0 | 0 | 0 | 3.65 | 35.17 |
| val | 149 | 142 | 7 | 26.738 | 3.820 | 57.1% | 8.77 | -1.22 | -1.22 | 4/3/0 | 0 | 0 | 0.93 | 27.67 |
| full | 702 | 669 | 33 | 58.253 | 1.765 | 33.3% | 3.31 | -8.39 | -1.30 | 11/22/0 | 0 | 0 | 4.58 | 62.83 |

## Integrity

### dev
- ✅ enter == trades + busy + pending_timeout/no_bar + open_end + bad_order — 553 == 26+527+0+0+0+0
- ✅ no overlapping trades (one-position) — overlaps=0
- ✅ pnl_r == net / risk_unit — bad=0
- ✅ SL/TP direction and exit_reason consistency — bad=0
- ✅ all checks — no errors

### val
- ✅ enter == trades + busy + pending_timeout/no_bar + open_end + bad_order — 149 == 7+142+0+0+0+0
- ✅ no overlapping trades (one-position) — overlaps=0
- ✅ pnl_r == net / risk_unit — bad=0
- ✅ SL/TP direction and exit_reason consistency — bad=0
- ✅ all checks — no errors

### full
- ✅ enter == trades + busy + pending_timeout/no_bar + open_end + bad_order — 702 == 33+669+0+0+0+0
- ✅ no overlapping trades (one-position) — overlaps=0
- ✅ pnl_r == net / risk_unit — bad=0
- ✅ SL/TP direction and exit_reason consistency — bad=0
- ✅ all checks — no errors

## By side

### dev

| side | n | net R | avg R | win | PF | maxDD R | TP/SL/TO |
|---|---:|---:|---:|---:|---:|---:|---|
| short | 26 | 31.515 | 1.212 | 26.9% | 2.44 | -8.39 | 7/19/0 |

### val

| side | n | net R | avg R | win | PF | maxDD R | TP/SL/TO |
|---|---:|---:|---:|---:|---:|---:|---|
| short | 7 | 26.738 | 3.820 | 57.1% | 8.77 | -1.22 | 4/3/0 |

### full

| side | n | net R | avg R | win | PF | maxDD R | TP/SL/TO |
|---|---:|---:|---:|---:|---:|---:|---|
| short | 33 | 58.253 | 1.765 | 33.3% | 3.31 | -8.39 | 11/22/0 |


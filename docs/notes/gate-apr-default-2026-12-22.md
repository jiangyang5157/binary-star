# Gate default: APR excluded (2026-12-22)

## Policy

- `scripts/experiment_gate.py` default: `--borrow-apr 0.0` (interest excluded).
- Default `net_r` / `avg_r` are **after taker fee + slippage**, not after margin interest.
- `interest:net_r>0` is not a Gate criterion when `borrow_apr=0`.
- `--borrow-apr 0.1` remains an optional sensitivity stress (then the interest criterion is added back and interest columns are shown).
- Old reports created before this change used `borrow_apr=0.1`; they are **legacy** and must not be compared directly with new default-0 reports.
- Live/Spot Margin accounting is unchanged: actual borrow interest is real and is **not** modelled by default now. `live-a-design.md` already notes actual audit does not include interest; monitor actual borrow.

## New default-0 Gate results for the three live strategies

| strategy | n std/noTO | net R std/noTO | avg R std/noTO | PF std/noTO | boot p05 std/noTO | quarter std/noTO |
|---|---:|---:|---:|---:|---:|---:|
| BTC `btc_pdva_r1` | 37/36 | +24.218/+23.594 | +0.655/+0.655 | 2.35/2.06 | +.1784/+.1029 | 1.00/.875 |
| XAUT `xaut_pdva_short_r1` | 79/60 | +37.867/+41.240 | +0.479/+0.687 | 1.80/2.12 | +.1375/+.2954 | 1.00/1.00 |
| ETH `eth_fund_short_r1` | 37/34 | +31.732/+31.806 | +0.858/+0.935 | 2.87/2.47 | +.2939/+.2239 | .625/.625 |

All three: **Gate PASS** under default 0 (TP/SL fail 0/0).
- BTC: `research/step13_btc_reset/reports/btc-pdva-ma2px55-nyoverlap-atr30-s3.5-t3-apr0.*` (ATR30 via `--set min_atr_percentile=30`).
- XAUT: `research/step12_xaut_reset/reports/xaut-pdva-short-weekday-atr60-s3.5-t3-notrend-apr0.*`
- ETH: `research/step14_eth_reset/reports/eth-fund-short-ma2px55-nyoverlap-f82-atr15-s4-t4-apr0.*`

Old `borrow_apr=0.1` metrics remain in the legacy reports; e.g. BTC avg .629 vs .655, XAUT .406 vs .479, ETH .835 vs .858. The change does not materially change the conclusion: low frequency and avg R around 0.5-0.9 are structural, not caused by interest.

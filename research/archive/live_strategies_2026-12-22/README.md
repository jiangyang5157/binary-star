# Frozen snapshot — four live-bound strategies (2026-12-22)

**Reference only. Do not edit these as part of new R&D.** Current live bindings remain in `config/strategy_decision.yaml`; this archive preserves the 4 releases/configs/source as they stood before the XAUT 21/55 reset.

| symbol | release | strategy | direction | priority |
|---|---|---|---|---:|
| BTCUSDT | `btc_trend_pullback_limit_r1` | `trend_pullback_limit` | long+short | 10 |
| XAUTUSDT | `ny_pdvah_rejection_short_r1` | `ny_pdvah_rejection_short` | short | 10 |
| XAUTUSDT | `capitulation_bounce_long_r1` | `capitulation_bounce_long` | long | 20 |
| ETHUSDT | `eth_funding_short_r1` | `eth_funding_short` | short | 10 |

## Snapshot contents

- `configs/strategy_decision.snapshot.yaml` — live binding as of 2026-12-22
- `configs/*_r1.yaml` — all four release definitions
- `src/*.py` — production evaluator source for the four strategies

## Evidence / reports

- BTC: `research/step10_alignment/reports/btc-align-old.*` (Gate reproduction: n=50/50, net +37.57/+36.58R, PF1.94/1.87, bootstrap +0.0839/+0.0461; PASS)
- XAUT pair: `research/step7_xaut/` (Step7 research/gates; live canary)
- ETH: `research/step9_eth_fut/eth-fut-fund-field-pct90-thr85-atr60-s2.5-t8-max20.*` (n=39/31, net +31.98/+50.78R, PF2.17/3.20, bootstrap +0.0309/+0.5057; PASS; fragile)
- All current live strategy research is **in-sample**; no pristine OOS; live had been canary-size only.

## Freeze policy

- New research: **XAUT long+short, trend default EMA21/55, EMA8 optional, EMA200 excluded**.
- Current 4 stay as-is until a new candidate is Gate/OOS-validated; no hot edits.
- Do not overwrite this archive when iterating new strategies.

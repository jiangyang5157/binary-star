# Step11 — EMA 8/21/55 vs 21/55 trend choice (offline)

**Scope: offline research only. No raw re-pull, no observation rebuild, no live/config changes.**
EMA200 remains in observation/features; 200 is not used as the trend stack in fast variants.

## Definitions tested

- `ma3`: EMA8 > EMA21 > EMA55 (long) / reverse (short); no price-side in trend.
- `ma2`: EMA21 > EMA55 (long) / reverse (short).
- `fast`: `ma3` + price above/below EMA55.
- `old`: current observation alignment (EMA8/21/55/200 + price vs EMA200).
- Also `ma3_slope` / `ma2_slope` requiring all involved slopes >0 / <0; `ma3_200` / `ma2_200` retaining price vs EMA200 as slow filter.
- BTC micro EMA200/55 (current), RSI, limit EMA21, SL/TP/pending unchanged unless a scan variant explicitly says `micro=no200`/`ema21`.
- ETH funding 90-event pct, ATR, TP band, SL/TP, no timeout unchanged.

## BTC `trend_pullback_limit` (720d futures observations)

Gate results (old from Step10 baseline):

| mode | n 72h / no-TO | net R | PF | maxDD | boot p05 | Gate |
|---|---:|---:|---:|---:|---:|---|
| **old 8/21/55/200** | 50 / 50 | 37.57 / 36.58 | 1.94 / 1.87 | −14.33 | +0.0839 / +0.0461 | **PASS** |
| fast 8/21/55 + px55 | 63 / 62 | 34.07 / 34.27 | 1.64 | −14.77 | −0.0328 / −0.0926 | REJECT |
| **ma3 + VP POC + no macro_trending** | 63 / 62 | 34.26 / 34.66 | 1.64 | −10.96 | −0.0721 / −0.0804 | **REJECT** |
| ma2 | — | — | — | — | — | **identical to ma3** in all 18 lab variants |

Key findings:

- **8/21/55 and 21/55 produced identical n/trades under all 18 scanned BTC micro/trending/VP combinations** — adding 8 made no difference for BTC once micro filters/price confirmation are applied.
- Requiring **all three slopes >0** (`ma3_slope`) collapses BTC to only 7 trades; too strict. Do **not** hard-require 3 slopes.
- BTC `ma3`/`ma2` with **VP POC** and no `macro_trending` looked better in lab pretest (rough n57 +42.7R, DD−10.96) but **exact Gate replay gave n63/62, net +34.3/+34.7, PF1.64, boot negative → REJECT**. Gate is authoritative.
- **Conclusion BTC: keep old 8/21/55/200 live strategy; 8/21/55 or 21/55 alone does not pass Gate; VP POC + removing macro_trending is not enough.** If a minimal trend is chosen for BTC, **21/55 is enough** (8 adds no value); 8 only matters as optional momentum.

## ETH `eth_funding_short` (720d futures observations, field-based)

Gate results:

| trend | n 72h / no-TO | net R | PF | maxDD | boot p05 | quarter | Gate |
|---|---:|---:|---:|---:|---:|---:|---|
| old 8/21/55/200 | 39 / 31 | 31.98 / 50.78 | 2.17 / 3.20 | −9.68 / −4.62 | +0.0309 / +0.5057 | .429 / .714 | PASS |
| **ma3 8/21/55** | 59 / 51 | 35.52 / 54.56 | 1.83 / 2.33 | −8.90 / −10.86 | −0.0211 / +0.2229 | .500 / .625 | **PASS** |
| **fast ma3+px55** | 57 / 49 | 37.78 / 56.73 | 1.92 / 2.46 | −8.88 / −9.79 | +0.0264 / +0.2714 | .500 / .625 | **PASS** |
| **ma2 21/55** | 72 / 61 | 36.56 / 43.07 | 1.69 / 1.85 | −12.41 / −12.47 | −0.0259 / −0.0025 | .500 / .625 | **REJECT** |

Lab pre-scan (rough, event-based) agreed on direction: ma3 n43 net82.0 PF3.56 DD−10.8; ma2 n53 net62.3 PF2.41 DD−15.25; ma2_200 n46 net61.3 PF2.63; ma3_slope n37 net71.8.

**Conclusion ETH:** 8/21/55 is materially better than 21/55; **21/55 fails Gate on bootstrap while 8/21/55 passes**. Requiring slopes is not necessary (ma3_slope weaker). Within 8/21/55, `fast` (stack + px55) has the best net/PF/DD and passes Gate; stack-only ma3 also passes but with more trades/lower PF. 8 adds value for ETH, unlike BTC.

## Selection

- **Global trend default: 8/21/55** — on BTC it is identical to 21/55 (no loss), on ETH it is better than 21/55 and passes Gate.
- **If per-symbol minimalism: BTC 21/55 is sufficient** (8 adds no measured value); **ETH use 8/21/55**.
- **Do not hard-require all slopes**; slope filters overfit/over-restrict.
- **Do not switch live yet**:
  - BTC current old 8/21/55/200 remains the only Gate PASS; fast candidate REJECT.
  - ETH old 8/21/55/200 remains live; fast 8/21/55 Gate PASS but quality softer; if switching, release/parity/tests and probably OOS validation needed.
  - XAUT ny/cap unaffected (no EMA alignment).
- **VP**: POC filter improved BTC lab metrics but exact Gate candidate still rejected; VP alone not a fix.
- **The "old micro EMA200" issue**: dropping micro 200 (`no200`/`ema21`) had only small lab effect and did not rescue BTC; ETH `fast` already uses old micro EMA200 and passes. So BTC failure is not just "another old 200" — 8/21/55 fast has lower PF/bootstrap on this sample.

## Artifacts

- `btc_scan_results.csv`, `eth_scan_results.csv` (lab pretests; Gate is authoritative)
- `reports/btc-choice-ma3-vp-poc-notrending.{md,json}` (REJECT)
- `reports/eth-choice-ma3.{md,json}` (PASS), `eth-choice-ma2.{md,json}` (REJECT)
- `strategies/btc_trend_choice.py`, `eth_funding_choice.py`
- No live release/binding changed; dashboard remains stopped; no orders.

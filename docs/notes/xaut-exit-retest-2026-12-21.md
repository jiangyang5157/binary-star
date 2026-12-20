# XAUT exit re-test (B: no timeout, valid fixed TP) — 2026-12-21

Trigger: anonymous report + user decision to test B (live no timeout, valid TP within Binance price band) instead of A (live 72h time stop).

## OCO price-band correction (important)

Binance `PERCENT_PRICE_BY_SIDE` ([docs](https://developers.binance.com/docs/zh-CN/binance-spot-api-docs/filters)):

- **BUY** price must be within `[avg * bidMultiplierDown, avg * bidMultiplierUp]`
- **SELL** price must be within `[avg * askMultiplierDown, avg * askMultiplierUp]`

XAUTUSDT (spot `exchangeInfo`, checked 2026-12-21): BUY `[0.8, 1.1]`; SELL `[0.9, 1.2]` → **20% band on the TP side**. BTC: BUY `[0.5, 1.2]`, SELL `[0.8, 2.0]`.

Earlier 10% calculation was wrong (bid/ask mapping reversed). Correct actual-filled TP distances:

| strategy | exit side | TP > 20% | rate |
|---|---|---:|---:|
| XAUT Trend Short | BUY | 16/49 | **32.7%** |
| XAUT VAL Long | SELL | 22/45 | **48.9%** |
| BTC Trend | SELL/BUY | 0/49 | 0% (max 16.4%) |

Conclusion unchanged: XAUT P0; preflight must use **BUY→bidMultiplier, SELL→askMultiplier**. Do not use the earlier 10% rule.

## B results — `--timeout-hours 0`, TP 3R/4R/6R, SL 5×ATR

Commands used existing sequence strategies with temporary configs; **no live config change**.

| strategy | target | n | net R | avg R | win | PF | maxDD | TP/SL/TO | TP max % of entry |
|---|---:|---:|---:|---:|---:|---:|---:|---|---:|
| XAUT Trend Short (5ATR stop) | 3R | 41 | +8.99 | +0.219 | 37.0% | 1.29 | −12.35 | 15/26/0 | 9.04% |
| XAUT Trend Short | 4R | 25 | **+12.57** | +0.503 | 36.0% | **1.63** | −11.25 | 9/16/0 | 9.09% |
| XAUT Trend Short | 6R | 27 | +12.32 | +0.456 | 26.0% | 1.50 | −9.54 | 7/20/0 | 8.72% |
| XAUT VAL Long (5ATR stop) | 3R | 27 | −11.94 | −0.442 | 18.5% | 0.52 | −15.29 | 5/22/0 | 7.52% |
| XAUT VAL Long | 4R | 27 | −7.17 | −0.265 | 18.5% | 0.71 | −12.48 | 5/22/0 | — |
| XAUT VAL Long | 6R | 25 | −9.22 | −0.369 | 12.0% | 0.63 | −12.58 | 3/22/0 | 13.94% |

- All TP distances for 3R/4R/6R are within the XAUT 20% price band (0 fail).
- **Trend Short**: no-timeout fixed TP remains positive but is much weaker than the 72h/20R research result (+32.72R PF1.95). n drops 49→25–27 because no timeout means positions stay open and block new signals. 4R is best PF; 6R slightly better DD; both need forward/paper.
- **VAL Long**: no-timeout fixed TP is **negative** (PF 0.52–0.71). Its original +13.57R / PF1.49 depends on 72h timeout. **B fails for VAL**.
- `--timeout-hours 0` results have no timeout exits; live semantics match (SL/TP only).

## Recommendation

1. **Do not start XAUT live now.**
2. **B for XAUT Trend Short** is worth further paper/re-audit: TP 4R or 6R, no timeout; do not carry old +32.7R into live expectations.
3. **VAL Long: C (keep research, do not live)** unless user explicitly wants A (live 72h time stop) or new research; B failed.
4. OCO preflight must be implemented before any live: correct side mapping + 20% XAUT band; skip invalid TP before entry.
5. `sideEffectType`: current code uses `MARGIN_BUY` for entry and exits (`execute_market_close`, `place_oco_order`). Binance docs: `MARGIN_BUY` auto-borrows; `AUTO_REPAY` auto-repays; **must verify/possibly switch exit side to AUTO_REPAY** before canary; do not assume current exit behavior is correct.
6. `decision_sources.py` O(n²) confirmed; fix with bisect before full paper replay (low effort).

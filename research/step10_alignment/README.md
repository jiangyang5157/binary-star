# Step10 — EMA8/21/55 fast trend vs old 8/21/55/200 (offline impact study)

**Scope: offline research only. No raw re-pull, no observation re-distill, no live/config changes.**
EMA200 is retained in observation/features; only the strategy-layer **macro trend direction** changes.

## What changed in the experiment

- **Old**: macro `alignment` = EMA8/21/55/200 stack + price vs EMA200 (existing observation field).
- **Fast**: macro `fast_alignment` = EMA8/21/55 stack + price vs EMA55; **200 removed from trend**; EMA200 value still available but not used for direction.
- BTC: `macro_trending` flag, micro EMA55/EMA200, RSI, limit entry, 2.5ATR SL, 6R TP, pending 120m all unchanged.
- ETH: funding 90-event pct >85, ATR pct≥60, TP band≤20%, 2.5ATR SL, 8R TP, no timeout all unchanged.
- XAUT `ny` (no trend) and `cap` (ADX/DI) not touched.
- Data: existing 720d futures observations; no raw re-pull; no observation rebuild. Research sequences in `strategies/btc_trend_align.py`, `eth_funding_align.py`; Gate reports in `reports/`.

## BTC `trend_pullback_limit` — old PASS, fast REJECT

| metric | old 72h | old no-TO | fast 72h | fast no-TO |
|---|---:|---:|---:|---:|
| n | 50 | 50 | **63** | **62** |
| net R after int. | 37.57 | 36.58 | 34.07 | 34.27 |
| avg R | 0.751 | 0.732 | 0.541 | 0.553 |
| PF | 1.94 | 1.87 | 1.64 | 1.64 |
| max DD | −14.33 | −14.33 | −14.77 | −14.77 |
| bootstrap p05 | +0.0839 | +0.0461 | **−0.0328** | **−0.0926** |
| quarter ratio | 0.875 | 0.625 | 0.875 | 0.625 |
| Gate | **PASS** | | **REJECT** (bootstrap) | |

**Impact:** orders **+13 (+26%)** standard / **+12 (+24%)** no-TO; net R **−9% / −6%**; PF **−15%**; DD similar; bootstrap flips negative.  
More trades, earlier trend — but more noise; **fast BTC no longer passes Gate**.

## ETH `eth_funding_short` — both PASS, fast adds orders but softer quality

| metric | old 72h | old no-TO | fast 72h | fast no-TO |
|---|---:|---:|---:|---:|
| n | 39 | 31 | **57** | **49** |
| net R after int. | 31.98 | 50.78 | 37.78 | 56.73 |
| avg R | 0.820 | 1.638 | 0.663 | 1.158 |
| PF | 2.17 | 3.20 | 1.92 | 2.46 |
| max DD | −9.68 | −4.62 | −8.88 | **−9.79** |
| bootstrap p05 | +0.0309 | +0.5057 | +0.0264 | +0.2714 |
| quarter ratio | 0.429 | 0.714 | 0.500 | 0.625 |
| Gate | PASS | | PASS | |

**Impact:** orders **+18 (+46%)** standard / **+18 (+58%)** no-TO; net R **+18% / +12%**; PF **−12% / −23%**; no-TO maxDD worse; bootstrap lower (still positive); no-TO quarter ratio lower.  
**Fast ETH still passes Gate**, but quality is softer and more sample; 2026 concentration/fragility remains from old candidate.

## Conclusion

- Dropping 200 from macro **trend direction** does make the system more responsive:
  - BTC orders +24–26%; ETH orders +46–58%.
- It is **not a universal quality improvement**:
  - **BTC fast: REJECT**; old is better.
  - **ETH fast: PASS**, net higher, PF/DD/bootstrap weaker; more trades but softer edge.
- **No live changes**: all 4 live releases/bindings unchanged; dashboard remains stopped; no orders. XAUT unaffected.
- If pursuing fast ETH, next should be 2020–2026 OOS + forward validation and compare funding field-based candidate; don't hot-switch.
- Compromise **fast 8/21/55 + EMA200 as separate slow price filter** was only rough-tested (not Gate); can be a next experiment if desired.

## Data-reference side finding

After the `data/` rename, `data/research/btc_fut_15m_720d/{BTCUSDT,XAUTUSDT}/history` were still symlinks to old `../../data_15m/...` and broken. Fixed to `../../../live_fut_15m/...`; BTC history now resolves. This was an actual missed reference from the rename; no other symlinks were found in `data/`.

Artifacts: `reports/btc-align-{old,fast}.{md,json}`, `reports/eth-align-{old,fast}.{md,json}`.

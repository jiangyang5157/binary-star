# Step12 — XAUT fresh R&D, trend default EMA21/55 (8 optional; 200 excluded)

**Status: started; no Gate-ready candidate yet; current 4 same; live untouched.**  
Current 4 strategies are frozen in `research/archive/live_strategies_2026-12-22/` and tag `live-strategies-2026-12-22`. This is a new track, not an edit of ny/cap.

## Pre-registered constraints

- Trend default: **EMA21/55** (`h_ema21 > h_ema55` / reverse).
- **EMA8 optional** as momentum/trigger; compare 21/55 vs 8/21/55.
- **EMA200 excluded** from trend/micro filters. No 200 in any new candidate.
- VP (POC, prior-day VAH/VAL) optional filter, not assumed magnetic.
- XAUT futures 254d observations (`research/step6/data/xaut_features.pkl`, 24,414 rows), no raw re-pull/obs rebuild.
- Offline only; no live changes.

## External/experience hypotheses (untrusted web, used only as hypothesis seeds)

- XAUT is 24/7 tokenized gold; weekends/liquidity fragmentation can create gaps/thin conditions → test weekday/session filters. [CFU/CMC liquidity note](https://coinmarketcap.com/community/articles/6b0323161bf7d33899ecfbb3/#1), [tokenized gold paper](https://ideas.repec.org/a/gam/jfinte/v5y2026i1p19-d1875823.html)
- 21 EMA > 55 EMA + price > 55 as uptrend; pullback to 21 EMA within 8 bars is a common gold heuristic. [TradingView note](https://www.tradingview.com/chart/XAUUSD/eSRm5iYt-Trend-pullback-trigger-three-checks-before-a-setup-is-marked/)
- Gold H1 trend-pullback often uses EMA21 pullback + RSI/ADX confirmation. [MQL5 product description](https://www.mql5.com/fr/market/product/197558?source=Unknown)
- Broad EMA-crossover backtests often lose after costs; treat 21/55 as a filter/hypothesis, not proof. [BacktestingMax](https://www.backtestingmax.com/backtests/best-ema-crossover)
- VP POC is not reliably a magnet; test POC/prior-day VAH/VAL only as conditional filters. [goldream VP study](https://t-goldream.com/en-us/column-post/strategy-lab-volume-profile-20261106)

## Initial scan (no Gate yet)

`scan_xaut.py` (2,592 configs) and `scan_xaut_long.py` (2,883 configs); results in `scan_results.csv` / `scan_long_results.csv`. No EMA200 used. Both sides screened.

### Short-side / breakout is the first interesting family

`ma3_px55` = EMA8>21>55 + close>55; `london_ny` = weekdays 07–21 UTC; breakout n20 prior high/low; stop 5ATR; TP 8R; no timeout; **both sides in this table**:

| candidate | n | net R | PF | maxDD | early / current / val |
|---|---:|---:|---:|---:|---|
| ma3_px55 london_ny atr20 s5 t8 n20 | 34 | +31.42 | 2.06 | −9.39 | +23.24 / +8.18 / +5.31 |
| ma3_px55 london_ny atr60 s5 t8 n20 | 25 | +33.19 | 2.63 | −8.13 | +26.89 / +6.30 / +1.00 |

**But side split is asymmetric:**
- atr20: long n16 −0.83R, short n18 +32.25R;
- atr60: long n11 +5.18R, short n14 +28.01R.

Short-only n=18/14 is below Gate min n=30; combined is long-drag. **No Gate run yet** — need either a more robust two-sided version or a short-only version with n≥30.

### Pullback family preliminary

`PB` top is tiny n (6–9) with one-sided/short results; not a candidate. n41 `ma2` ny_overlap atr40 s3.5 t6 has early +23.5R but current −4.96R / val −3.79R → reject. No Gate-ready pullback.

### Prior-day VAH/VAL mean reversion

No-trend weekday atr60 s3.5 t3: n82 net +26.39R PF1.44 DD−12.2; early +14.06 / current +12.33 / val +4.48. But **long side −9.0R (43 trades), short side +35.38R (39 trades)**; this is a short mean-reversion candidate, **not a 21/55-trend candidate**. Do not force it into the 21/55 default; keep as a research observation only.

### Long side is weak so far

`scan_xaut_long.py` (RSI oversold + CLV + ATR; context none / bear 21/55 / bull 21/55 / 8/21/55):
- best n≥15: `bull21_55 london_ny atr40 rsi30 clv0.3 stop2.5 tgt4` n21 net **+6.44R**, PF1.36, DD−8.06;
- n too small / PF weak; **no quality long** in initial scan.
- The old `cap` long relied on ADX/DI, not 21/55; that is reference experience only, not reused.

## Current read

- 8/21/55 appears to add value to the XAUT **short breakout** vs 21/55 (`ma3` net +33.19 / n25 vs `ma2` +26.76 / n23), but this is pre-Gate and n<30.
- **No 21/55 long candidate yet.**
- Next: Gate the short breakout variants if n can reach 30 without long drag; extend XAUT long hypotheses (capitulation/else) under 21/55 without 200; test session/weekend and VP; then strict Gate/OOS. Do not change live.

## Artifacts

- `scan_xaut.py`, `scan_long.py`, `scan_results.csv`, `scan_long_results.csv`
- current 4 frozen: `research/archive/live_strategies_2026-12-22/`; tag `live-strategies-2026-12-22`
- no live/config changes; dashboard stopped; no orders.

## Gate attempt — XAUT breakout candidate (exact replay)

Candidate: `ma3_px55`, London/NY weekdays (07–21 UTC), n20 prior high/low breakout, ATR pct≥20, stop 5ATR, TP 8R, both sides, market, no timeout.

- `reports/xaut-breakout-ma3px55-london-atr20-s5-t8-n20.md`
- **Gate REJECT** (exact `research_audit` on `data/live_fut_15m`):
  - standard: n=80, net **−16.52R**, PF 0.80, boot −0.518; timeout 47; **tp_fail 2**;
  - no-timeout: n=33, net **+10.16R**, PF 1.49, boot −0.501; **tp_fail 1** (price-band);
  - quarter ratio 0.333 both.
- Lab pre-scan had shown n=34, +31.42R; **exact Gate replay is authoritative and rejects** (n/no-timeout 33; quality much weaker; TP-band failure too). Do not accept the lab row as a candidate.
- Root cause of lab-vs-Gate difference not yet solved; treat lab scans as only a screen, never as Gate evidence.
- `xaut_breakout.py` is research only; no release/binding.

### Current state after round 2

- No XAUT 21/55 candidate is Gate-ready.
- Short breakout lab result did not survive exact Gate; long scan still weak (best n≈21 +6.4R, no Gate).
- Current 4 live strategies remain the frozen reference; no live/binding changes; dashboard stopped.
- Next: fix/align lab vs Gate discrepancy (features/observation date range; session fields; TP-band check) before more candidate scanning; then retry XAUT long+short with exact Gate semantics.

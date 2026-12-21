# ETHUSDT long-only — extended-history research (Step8, 2026-12-21)

**Status: no quality long candidate retained; no live/release/binding.**
This continues `README` (720d spot research; short candidate only). The user asked to continue ETH long research.

## What was added

### Data: 8+ years of ETHUSDT spot

- Binance Vision **spot** 15m: **326,963** bars; 1h: **81,755** bars
- 2017-08-17 → 2026-12-19 UTC
- 32 gaps, all in 2017–2021/2023-03 (no gaps after 2023-03-24); we used **2019-01 onward** for features (279,079 bars) and did not fill old exchange gaps.
- isolated root `data_15m_eth_long`; live `data_15m` untouched.
- Features: `build_long_features.py`; 279,079 rows; causal:
  - 15m micro prices/EMA/RSI/ADX/ATR/CLV/volume/ATR percentile
  - prior **closed** 1h / 4h / daily EMA/RSI/ADX/ATR (shifted before merge)
  - prior-day high/low; ATR percentile 240 bars; matched exact observation definitions where possible:
    - ATR = rolling-mean 14 (not EWM); percentile = last 240 ATR values;
    - alignment = EMA8/21/55/200 stack + price vs EMA200.
  - overlap parity vs 720d observations: ATR exact; `h_align` 96.7%, `m_align` 95.7%, ATR-percentile corr 0.998. Still an approximation; Gate uses exact observations.

### Long scans (2019–2026)

Files: `explore_long_regime.py` (384 configs), `explore_long_tight.py` (256 configs); results in `data/explore_long_regime_results.csv`, `data/explore_long_tight_results.csv`.

Hypotheses: macro/4h/daily bullish pullback, breakout, capitulation/oversold reversal, VWAP/prior-low mean reversion, with stop 2–6 ATR and target 4–12R, no timeout.

**Train 2019–2023; OOS 2024–2026; recent 2025–2026.**

## Findings

### 1) Long edge exists only in older bull regimes / early training, not in current regime

Examples (raw 2019–2026 features; full / train / OOS / recent):

| family | n | full net R | train net | OOS net | recent net | PF | DD |
|---|---:|---:|---:|---:|---:|---:|---:|
| PB h_bull pullback, stop6, TP12R | 131 | +81.0 | +82.71 | −1.71 | +8.60 (720d n=28) | 1.68 | −23.17 |
| BRK n96 atr60 s3.5 t6 | 536 | +130.67 | +122.54 | +8.13 | −4.25 | 1.28 | −31.05 |
| BRK n96 atr60 s3.5 t8 | 446 | +96.6 | +59.85 | +36.75 | +10.48 | 1.24 | −38.89 |
| BRK n40 atr60 s4 t6 | 523 | +101.97 | +92.96 | +9.01 | −11.86 | 1.23 | −36.37 |

(Exact split numbers for selected rows are in the CSVs; the raw feature table was rebuilt twice while matching observation formulas, so the final CSV is authoritative.)

The visible long profits are **mostly 2019–2024 bull / early**; current 2025–2026 is at best marginal (some candidates negative). The earlier 720d (2024-12→2026, −55.8%) period has no durable long edge: exact Gate rejects both breakout candidates, and the PB12R pullback has only 28 trades over 720d and is not price-band-safe.

### 2) Exact Gate rejects the long candidates in current 720d data

Because the long-history observations are not built for 2019–2026 (2h+ / ~10GB; only 2024-12→2026 exact observations exist), Gate was run with **exact 720d observations**:

**A. `eth_long_breakout` n40 / ATR60 / stop4 / TP6, market, no timeout**

- standard 72h: n=243, net **−29.36R**, PF 0.86
- no-timeout: n=123, net **−10.70R**, PF 0.95
- bootstrap p05: −0.31 / −0.43; TP/SL fail 0/0
- **REJECT** (net <0, bootstrap <0)

**B. `eth_long_breakout` n96 / ATR60 / stop3.5 / TP8**

- standard: n=186, net **−26.15R**, PF 0.85
- no-timeout: n=118, net **−6.46R**, PF 0.98
- bootstrap p05: −0.38 / −0.50; TP/SL fail 0/0
- **REJECT**

Gate reports: `reports/eth_long_breakout_*_{gate.md,gate.json}`.

Raw 8y features had shown B positive (+10.48R over the same 720d window), but exact observation features/Gate are authoritative and show **negative**. This is exactly why we did not rely on raw-feature long stats.

### 3) Long pullback with large target (TP12R) is not live-valid

Strong raw long pullbacks use TP 12R with stop 5–6 ATR → **60–72 ATR** target. At ATR percentile≥60, this likely violates ETH's **20% PERCENT_PRICE_BY_SIDE** TP band; these are not live-valid. Tight-stop/lower-TP versions that satisfy price-band economics lose the edge or have severe DD.

## Conclusion

- **No quality ETH long candidate for current live**.
- The long edge seen in 8y data is **bull-market dependent / concentrated in earlier training regimes**, and exact 720d Gate rejects breakout candidates.
- Do **not** release, bind, or paper-live a long from this research yet.
- The retained ETH asset remains the **short-trend research candidate** from `README` (also not live-approved; fragile).
- If continuing: build exact observations for 2024–2026 or 2019–2026 and Gate a **regime-conditional long** on a proper OOS window; do not tune on the same 720d; better to wait for a bull regime or use a separate research budget.

## Files

- `build_long_features.py`, `explore_long_regime.py`, `explore_long_tight.py`
- `strategies/eth_long_breakout.py`, `configs/eth_long_breakout.yaml`
- `data/explore_long_regime_results.csv`, `data/explore_long_tight_results.csv`
- `reports/eth_long_breakout_*` Gate reports
- `research/experiments.jsonl`: 2 new long Gate trials + 640-scan batch; cumulative **42,584**

**No live binding, no release, no orders; BTC/XAUT live untouched.**

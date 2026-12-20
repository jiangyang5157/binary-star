# XAUT 254d — mean-reversion search (negative evidence + later VP boundary successes, 2026-12-21)

> **Update:** earlier broad MR families were negative, but a targeted **VP boundary** test found two mean-reversion assets: **XAUT VAL Reclaim Long** (n45 +13.565R, PF1.49) and **XAUT VAH Rejection Short** (n22 +5.164R, win63.6%). See their reports. The negative evidence below remains for the other families.

Research only; all available XAUT (254d). Same lab: next-open market entry, fixed SL/TP, 48h default, fee 0.075%/side, XAUT slip 1 USD, one-position.

## Long mean-reversion families tested (all negative)

- macro below VAL / micro below VAL / macro above VAH (continuation long)
- macro RSI14 <30 / <35, micro RSI <25/<30
- micro Bollinger lower band
- macro/micro VWAP 24h distance < −2 ATR
- range + below VAL, macro down + below VAL
- stop 2–5 ATR; target 0.5–20R; ATR filter 0/30/50/60

Best long subset was still negative (e.g. range+below_val atr≥50 s5 t0.5: n49 −9.90R, win 63.3%, PF 0.49), reflecting fee + wide stop. No quality long MR asset.

## Short mean-reversion

- macro RSI >70 with ATR≥60, s4 t20: n64 +20.0R, PF1.48, DD−19.1 — weakly positive but low win (43.8%), large DD, not high-win/small-R; early +16.8/current +3.2; not promoted.
- macro above VAH / micro above VAH / micro RSI>70/75 / BB upper — mostly negative or weak.
- micro RSI/BB/VP rejection exploratory set (explore5) negative.

## Conclusion

No XAUT high-win/small-R mean-reversion asset. XAUT is in a persistent down regime; short trend-pullback is the retained XAUT asset. Do not force "mean reversion"; continue only new hypotheses.


## Recheck with 48/72/96h horizons and wider stops

3,456 long MR configs (macro below VAL, micro below VAL, macro RSI<20/25/30, micro RSI<25/30, BB lower, VWAP, down/range filters; ATR 0/40/50/60; stop 3–6 ATR; target 1.5–20R; timeout 48/72/96). 105 positive subsets, all tiny/weak:
- best: macro RSI14<20, s5, t2, 72h: n27 **+4.20R**, avg +0.156, win 55.6%, PF1.33, DD−5.47 — early +7.64 but current −3.44, val −1.30; not replicable/quality.
- No long mean-reversion asset. Short overbought RSI weak; no high-win/small-R XAUT asset.


## Long strong-trend recheck / sweep families

- `f_macro_trend_strong` / `f_macro_trending` / bull-flow long with ATR≥0/40/50/60, stop 3–5, target 4–20R, limit/market, 48/72h: 2,304 configs → only 1 positive (n77 +1.50R, PF1.02); no long asset.
- Sweep/VWAP/CVD/wick/volume-climax/PD-sweep families on XAUT (explore9/13/14) were strongly negative after fee/ATR; low ATR periods inflate feeR; no mean-reversion asset.
- XAUT long trend and long MR both absent in 254d; short trend-pullback remains the only retained XAUT asset.

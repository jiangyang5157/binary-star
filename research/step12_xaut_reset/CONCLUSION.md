# XAUT 21/55 reset — research conclusion (2026-12-22)

## Status

- Current 4 live strategies frozen: `research/archive/live_strategies_2026-12-22/`, tag `live-strategies-2026-12-22`.
- No live/config/binding changes; dashboard stopped; no orders.
- Fresh XAUT research used 254d futures features; no raw re-pull/obs rebuild; **EMA200 excluded**; EMA21/55 default; EMA8 optional; VP optional.

## What was done

1. Web/literature + experience hypotheses: XAUT 24/7 tokenized gold, weekend/session liquidity, 21/55 trend + EMA21 pullback, VP/VAH behaviour, EMA cross cost caution.
2. Scans:
   - trend pullback, breakout, prior-day VAH/VAL mean reversion (`scan_xaut.py`, 2,592 configs);
   - long RSI/CLV capitulation (`scan_xaut_long.py`, 2,883 configs);
   - long ADX/DI (`scan_long_adx_results.csv`, 1,304 rows) and macro-ATR stop (`scan_long_hatr_results.csv`, 981 rows).
3. Exact Gate replay on XAUT live observations.
4. Root-cause fix: feature `hour/dow` = bar-open UTC vs observation `context.hour_utc` = bar-close; breakout sequence corrected to bar-open; corrected Gate still rejected.

## Results

### 21/55 trend candidates

- **No Gate-ready XAUT short or long under 21/55.**
- Breakout (`ma3_px55`, London/NY, n20, ATR>=20, 5ATR SL, 8R TP, both sides):
  - corrected Gate standard: n79, net −16.76R, PF0.79, boot−0.519, tp_fail2 → REJECT;
  - no-timeout: n31, +20.97R, PF1.95, boot−0.396, tp_fail1 → REJECT.
- Long: weak. Best with n>=25: ~+4.45R, PF1.25; ADX/DI or macro-ATR long best ~+5.2R, PF1.30, val negative; no Gate pass.
- Pullback: tiny n/current negative; no candidate.

### No-trend mean-reversion short (exception)

- Prior-day VAH rejection, weekday, ATR pct>=60, 3.5×micro ATR stop, 3R TP, market, no trend, no 200:
  - Gate **PASS**: n=78/60; net +31.70/+37.53R; PF1.74/2.12; DD−11.51/−10.55; boot +0.0727/+0.2386; quarter 1.00/1.00; tp/sl fail 0/0.
- Adding 21/55 bearish context reduces n to <=34 and weakens current/val; no Gate.
- **This is a mean-reversion short, not a 21/55 strategy.** After user clarification (mean-reversion may be trend-free; only EMA-based strategies need prefer 21/55), it was **released/bound on XAUT 2026-12-22** as `xaut_pdva_short_r1`; old XAUT short `ny` archived; old `capitulation_bounce_long` long restored/retained; no new XAUT long.

## Recommendation / decision required

- If **21/55 applies to all strategies**: XAUT has no Gate-passing long or short in this 254d sample; do not replace the frozen XAUT pair yet.
- If **mean-reversion may be trend-free** (user clarified 2026-12-22): the prior-day VAH short is a Gate-PASS short candidate; **released/bound** as XAUT short; old `capitulation_bounce_long` was retained after XAUT release, then removed on 2026-12-22 when user approved both new strategies live; XAUT is now short-only; no XAUT long.
- Do not force 21/55 or add 200 to rescue; report the negative result.

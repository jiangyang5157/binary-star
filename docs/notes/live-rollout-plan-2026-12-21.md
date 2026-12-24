# Live rollout plan — 2 symbols / 3 strategies (2026-12-21)

> **Historical plan (2026-12-21).** The rollout scope below uses old
> trend-pullback releases; current bindings are `btc_pdva_r1` and
> `xaut_pdva_short_r1`. Current state:
> [../IMPLEMENTATION_PROGRESS.md](../IMPLEMENTATION_PROGRESS.md).

## Scope

| symbol | release | strategy | direction | priority | order | audit horizon | live timeout |
|---|---|---|---|---:|---|---:|---|
| BTCUSDT | `btc_trend_pullback_limit_r1` | `trend_pullback_limit` | long+short | 10 | limit @ EMA21 | 72h | **none; SL/TP only** |
| XAUTUSDT | `xaut_trend_pullback_short_r1` | `xaut_trend_pullback_short` | short-only | 10 | limit @ EMA21 | 72h | **none; SL/TP only** |
| XAUTUSDT | `xaut_val_reclaim_long_r1` | `xaut_val_reclaim_long` | long-only | 20 | market | 72h | **none; SL/TP only** |

- canonical data root `data/live_fut_15m`; profile `15m_1h_m15`; 15m cycle; VA84.
- XAUT: `max_positions=1`, `selection=priority`; Trend Short priority 10 dominates; VAL Long priority 20; not simultaneous.
- `XAUT VAH Rejection Short` is research satellite only; **not bound**.
- risk_pct 0.5% per trade; fee 0.075%/side; BTC stop slippage 10 USD; XAUT stop slip 1 USD; one-position; no 5m/partial/trailing; no trailing/exit overlay.
- 72h is **research/audit horizon only**; live has **no position timeout** (accepted). Limit pending 120m is order expiry, not position timeout.

## Preflight — status

| check | status |
|---|---|
| `config_validate` | **0 errors / 0 warnings** |
| tests | **228 passed** |
| BTC production entry parity | **69/69** research enter signals |
| XAUT Trend Short parity | **2957/2957** |
| XAUT VAL Reclaim Long parity | **559/559** |
| live loop / orders | **not started; 0 orders** |
| complete paper replay | **NOT DONE** (production entry parity only; full execution/limit-fill parity pending) |
| pristine OOS | **none**; all 720d / 254d used for diagnosis |

## Expected frequency (research averages, not a guarantee)

| symbol / strategy | filled orders | avg | notes |
|---|---:|---:|---|
| BTC Trend Pullback Limit | 50 / 720d | **≈14.4d / filled order** (≈2.1/mo) | 69 signals; 19 busy; 49 closed +1 open |
| XAUT Trend Pullback Short | 49 / 254d | **≈5.2d / filled order** (≈5.8/mo) | 101 limit orders placed (49 fills + 52 pending expiries) |
| XAUT VAL Reclaim Long | 45 / 254d | **≈5.6d / filled order** (≈5.3/mo) | 559 signals; 514 busy |
| XAUT combined (priority/one-position) | 94 / 254d additive | additive ≈2.7d; **actual likely 3–5d** | **31.1% of VAL enter signals overlap Trend short signals**; priority 10 suppresses them; busy/pending also reduce |
| 2 symbols combined | — | rough **1/2–3d** order across both | not additive; regime dependent |

No guarantee: can be weeks without a BTC trade; XAUT can have clusters.

## Go-live steps (user/dashboard)

1. Confirm `config/strategy_decision.yaml` is the committed version:
   - BTC: `trend_pullback_limit` / `btc_trend_pullback_limit_r1`, priority 10.
   - XAUT: `xaut_trend_pullback_short` priority 10 + `xaut_val_reclaim_long` priority 20; max_positions 1.
2. Refresh/reload dashboard; verify `/api/bindings`/live card shows 3 releases and audit timeout 72 (release override).
3. Confirm live account/cap/risk; start with **small cap / conservative risk** for initial forward validation.
4. **Arm / Start** only by user (research does not start live loop/place orders). Start one symbol at a time if possible; check BTC first.
5. Observe first cycles: no duplicate orders; one position per symbol; limit pending 120m; XAUT priority/busy; SL/TP.
6. No manual chase; no parameter change after seeing first losses; record first 20–30 fills before scaling.

## Monitoring / alerts

- Per symbol: submitted orders, fills, pending expiries, busy/suppressed counts, open position, SL/TP, realized R, maxDD.
- XAUT: track how often VAL Long is suppressed by Trend priority and by busy; compare with standalone research expectations.
- BTC: low frequency (~14d); validate limit fill and pending expiry.
- Daily/weekly review: actual fill vs research limit assumptions, fee/slippage, live timeout (none) vs 72h audit.
- Stop/Disarm triggers: repeated order errors, >15R drawdown, unexpected duplicate positions, symbol/pair mismatch, execution/account issues, or user risk limit.

## Rollback

- Dashboard Stop/Disarm first; ensure no pending/open position or handle manually.
- Restore previous bindings if desired:
  - BTC old release remains `ema_adx_band_btc_v1` (`strategy: ema_adx_band`) — available in `config/strategies/`.
  - XAUT old release remains `ema_macro_trend_xaut_v1` (`strategy: ema_trend`) — available.
  - Revert `config/strategy_decision.yaml` changes and re-run config_validate; no deletion of new releases needed.
- Do not delete old data/artifacts; XAUT/ BTC history retained.

## Known gaps / decision

- **Conditional Go for production binding**: config, production evaluators, releases, entry parity, tests all pass; bindings are live-ready.
- **Not fully production-validated**: full 720d/254d paper replay (execution/limit-fill parity) is not complete; all research data used in diagnosis; no pristine OOS.
- If the user chooses to Arm/Start now: start small, monitor first fills, and treat it as live forward validation. If paper replay is required before live, run it first.
- No live orders placed by the agent; user starts via dashboard.


## Clean baseline before live (checked 2026-12-21)

- Dashboard server: **not running** (port 8123 not listening); no live sessions / armed state (in-memory; none).
- Live root `data/live_fut_15m` counts, both BTCUSDT and XAUTUSDT:
  - strategy_decision: **0**
  - portfolio_decision: **0**
  - execution: **0**
  - execution_outcome_audit: **0**
  - portfolio_outcome_audit: **0**
- No `data/live_fut_15m/live.lock`, no ledger/execution dirs, no open positions.
- Observations intact: BTC 34,645; XAUT 24,414.
- Old pre-reset Step4 artifacts (BTC 34,564 strategy_decision + 35 audits; XAUT 24,332 strategy_decision + 261 audits; ~231 MB) were moved to **`data/live_fut_15m_archived_step4_20261221/`** during cleanup, then **deleted on 2026-12-21 per user request**; no backup. Live root remains clean.
- `data/research/btc_fut_15m_720d` contains research/paper artifacts only; not the live root.

## Does live block development of other symbols?

- Live manager: **one server process may own multiple per-symbol loops** (`_LIVE: Dict[str, LiveLoop]`; one thread per symbol; no global symbol limit). Starting BTC and XAUT does not block starting another symbol inside the same server.
- `live.lock` is a **per-DATA_ROOT process lock**: you cannot run a **second dashboard/live server** for `data/live_fut_15m` while one owns live loops. Research scripts do not take this lock.
- Research/dev for other symbols is **not blocked**: run it in separate processes and, preferably, a separate research root (`data/research/btc_fut_15m_720d` / new root). Do **not** rebuild observations or mutate `data/live_fut_15m` while live is running.
- Live loops share `data/live_fut_15m` raw/artifacts; avoid concurrent research writes there.
- Adding a new symbol requires raw data, manifest/observations, strategy release, binding, and a Start from the same dashboard server; code changes/restart will stop in-memory live sessions (disarm/stop semantics), so do not restart the server while a live position/pending order is open.


## 2026-12-21 BLOCKED — XAUT live hold

Anonymous risk report confirmed; do **not** Arm/Start XAUT live:

- XAUT `PERCENT_PRICE_BY_SIDE`: BUY band `[0.8,1.1]`, SELL `[0.9,1.2]`; actual XAUT TP outside 20% band: Trend 16/49 (32.7%), VAL 22/45 (48.9%); OCO failure → emergency market close.
- OCO preflight not yet implemented; correct mapping is BUY→bidMultiplier, SELL→askMultiplier.
- XAUT 20R + no live timeout mismatch; B re-test: Trend no-timeout 4R/6R remains positive but weaker (n25/27, ~+12.5R); VAL no-timeout is negative (PF 0.52–0.71) → VAL C (no live) unless A is chosen.
- `sideEffectType` exit check (`MARGIN_BUY` vs `AUTO_REPAY`) pending.
- full paper replay pending; O(n²) decision source fix pending.
- See `docs/notes/xaut-exit-retest-2026-12-21.md`.


## 2026-12-21 — OCO preflight + exit AUTO_REPAY implemented (replay deferred)

- `src/infrastructure/binance/price_filters.py`: `PERCENT_PRICE_BY_SIDE` checker; **BUY→bidMultiplier, SELL→askMultiplier**.
- `BinanceMarginClient.get_price_filters/get_avg_price`; `BinanceMarginBroker.preflight_order`; `ExecutionRunner` now rejects entry before ledger/submit when TP/SL/limit is outside the band (fail-closed on unavailable metadata; fake clients without filter support tolerated).
- Exit paths `execute_market_close`, `execute_partial_market_close`, `place_oco_order` now use `AUTO_REPAY`; entry market/limit remain `MARGIN_BUY` (per Binance margin sideEffectType semantics; canary verification still required).
- Tests: 232 passed; commit `bd5cf836a`.
- Full paper replay: deferred per user request (still >3min unfinished after source bisect + quiet mode); **not complete**; no live start/orders. Live root remains 0.


## 2026-12-21 — XAUT paused / VAL C

- `config/strategy_decision.yaml`: XAUT `portfolio.live_enabled: false`; VAL Long removed from live binding (C); only old Trend placeholder remains (not cleared; must not start).
- `start_live` now refuses when `portfolio.live_enabled` is false; `validate_portfolio_rules` validates bool.
- BTC binding unchanged; live root remains 0; no orders.


## 2026-12-21 — Phase 2 minimal gate result

- Added `research/experiments.jsonl` (baseline 31,689 saved Step5/Step6 exploration rows; approximate, includes copied families) and `scripts/experiment_gate.py`.
- Gate: standard 72h + `--timeout-hours 0`, exchangeInfo TP/SL exceedance==0, bootstrap p05, quarter ratio, n>=30, 10% APR interest sensitivity.
- XAUT Trend B candidates 3R/4R/6R: **all REJECT**:
  - 4R: n25<30, bootstrap p05 <0; standard n49; net after interest positive.
  - 6R: n27<30, bootstrap p05 <0.
  - 3R: n41 but bootstrap p05 <0, quarter ratio 2/3.
- Therefore XAUT Trend B does not pass the gate; XAUT remains paused; VAL=C; BTC is the only live candidate.
- Reports: `research/experiments/2026-12-21/`; tests 235; no live start/orders.


## 2026-12-21 — Step7 XAUT pair release

- Released `ny_pdvah_rejection_short_r1` (short, priority 10) + `capitulation_bounce_long_r1` (long, priority 20); XAUT `live_enabled: true`; old Step6 Trend/VAL removed; `macro_vah_rejection_short` not selected.
- Production parity: ny **301/301**, cap **153/153** signals; 235 tests; config_validate 0/0.
- Estimated fills: combo n75 / 254d = **0.295/day**, ~1 per 3.4 days, ~8.9/month; busiest suppression; market orders, no pending; no guarantee.
- Important caveat: pair is a post-hoc combo; individual Gate REJECT; combo no-timeout bootstrap p05 +0.007 from `check_portfolio_combo.py`; **not official 72h dual Gate**; canary only; do not treat as validated production.
- **Dashboard server restart required** to load new strategy modules/releases; do not restart while BTC has open position/pending order.


## 2026-12-21 — orphan/manual close fix

- Manual XAUT position while live running was adopted as orphan `_tracked` (fill_ts=0); manual close raised `exit detected but fill timestamp unknown; refusing to aggregate trades` every tick, blocking XAUT decisions.
- Fix: when an orphan `_tracked` position goes flat with unknown fill_ts, log warning + clear `_tracked` + return; no exit event / no trade attribution (manual trade not owned by live ledger). BTC unaffected.
- Regression test added in `tests/unit/test_live_broker.py`.
- **Restart dashboard to load fix**; old process still has the blocking behavior.


## 2026-12-21 — ETH Step8 short release

- Released/bound `eth_trend_short_r1` (short-only, priority 10) on ETHUSDT; `live_enabled: true`; **no ETH long**.
- Recipe: macro `bearish_stack` + micro RSI14 >65 + ATR percentile >=60; market; 5x micro ATR SL; 4R TP; no live timeout; risk 0.5%.
- Gate PASS (72h/no-timeout, 10% APR, spot exchange filters): std n=71 +25.62R; no-TO n=45 +35.28R; PF 2.26; DD −8.44R; boot p05 +0.2286; 0 TP/SL fail; quarter 0.625.
- **Fragile**: n=45; early boot p05 −0.157; 2026Q4 7 trades +17.33R; RSI60 variant fails bootstrap; multiple testing; **canary only**.
- Data path: `data.spot_symbols=[ETHUSDT]`; `store.history.ensure_history` uses public **Binance Spot klines** (`/api/v3/klines`) and skips futures derived for ETH; ETH raw history (spot, 690d) installed in `data/live_fut_15m/ETHUSDT/history`; live root observations build on demand.
- Production evaluator `src/pipeline/strategy_decision/eth_trend_short.py`; release `config/strategies/eth_trend_short_r1.yaml`; binding `config/strategy_decision.yaml`; instrument `config/instruments.yaml`.
- Parity: research signals 385 / production 385; tests **239 passed**; config_validate 0/0.
- **Dashboard restart required** to load new code/config and use ETH spot path; do not restart while BTC/XAUT has open position/pending. I did not start/stop the dashboard.
- Caveat: P1 spot vs futures for BTC/XAUT remains unchanged; ETH is spot. Full paper replay pending.


## 2026-12-22 — ETH futures funding-short live release (post user stop)

- User stopped ETH + dashboard; live spot `data/live_fut_15m/ETHUSDT` was deleted and replaced with **USD-M futures** raw + funding derived; `spot_symbols` is now `[]`.
- Old spot `eth_trend_short_r1` unbound (it failed futures revalidation).
- New release/binding: `eth_funding_short_r1` / `eth_funding_short` (short-only, priority 10, `live_enabled: true`), execution remains **Spot Margin**.
- Rule: macro bearish_stack + funding_rate 90-event percentile >85 + micro ATR percentile>=60 + TP band feasibility (`target_r*atr_stop*ATR/close <=20%`); market short; SL 2.5×ATR; TP 8R; no timeout; risk 0.5%.
- Observation: added additive `positioning.funding_rate.percentile_90e` / `z_90e`; backfilled 68,150 futures research observations; live builds on demand.
- Gate (field-based candidate): std n39 +31.98R PF2.17 DD−9.68; no-TO n31 +50.78R PF3.20 DD−4.62; boot p05 +0.0309 / +0.5057; 0 TP/SL fail; quarter ratio noTO 0.714.
- Production parity 555/555 signals; 239 tests; config_validate 0/0.
- **Fragile**: no-timeout n31; 2026 concentration; standard quarter 0.429; 2020–2026 validation event-based: train weak/2024 negative/2026 dominated; funding-only data (OI/LS long history unavailable). **No long**.
- Dashboard was not restarted by agent; user must restart, Arm and Start ETH.

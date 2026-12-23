# BinaryStar — full-project code review + R&D report
Date: 2026-12-23 (NZ) · branch `develop` · reviewed HEAD at start `8a0e3a08d`; one P0 fix committed during review as `3dcf28c87` · tests: **249 passed**

## 0. Scope and method

Read-only deep review of the paths that matter to real/paper order flow, strategy research and the dashboard, plus three independent parallel reviews (execution/email, research/Gate, dashboard/API/UX). I ran the full test suite and read-only probes; I did **not** start/stop a live session, change a binding or send an exchange order. I found and fixed one current operational bug: Paper Live stale-history deadlock (`3dcf28c87`); all other findings below are recommendations, not silent code changes.

Not every legacy file (analyzer/LLM stack, archived strategy prototypes) was line-audited. The review covers the current live/paper path end-to-end.

---

## 1. Executive verdict

**The system is a good deterministic research/execution prototype, but it is not yet production-validated and there are real-money safety gaps.**

What is solid:
- Deterministic decision/execution core, explicit `mode` provenance, separate paper/live ledgers;
- strong escaping / security headers / request-flow logs; mode lock is implemented both in UI and backend;
- clear HOLD reason/evidence (Strategy checks); HOLD/evidence and Paper/Live UX improved a lot;
- fees/slippage and both 72h/no-timeout Gate are taken seriously; no lookahead found in the time audit;
- current 3 live strategies obey the EMA rule (21/55 or no trend; no EMA200; no EMA8).

What worries me most:
1. **Real-money start/stop is unauthenticated + CSRF-able by default** (and Arm gating was removed) — P0.
2. **Execution state integrity**: stop can leave a live pending entry; OCO protection is not idempotent; rejected entries leave zombie `submitted`; fills/exits while loop is down cannot be reconciled; live fee/avg-entry accounting can be wrong — P0/P1.
3. **Research Gate is in-sample**: no true OOS, no multiple-testing correction, huge trial count (~54k ledger entries), data-root/coverage drift, weak quarter/bootstrap — P0 for the claim "validated".
4. **Data coverage/root mismatch**: Gate reports on 720d research roots, but the live root has much shorter coverage (BTC ~34.8k obs/360d, XAUT ~24.6k/254d, ETH only 37 obs/1.5d at review time; history last bar 20:15 UTC while wall time 00:28 UTC). This is not a stable production dataset.
5. **Paper Live has no true fill validation**; order-flow/L2 data is missing; current live record has no meaningful real-fill sample yet.
6. **No global risk budget**: per-symbol 1% is not a portfolio cap; cap > equity can make risk larger than the chosen %; no daily-loss / max-open-risk / stop-all / flatten control.

---

## 2. Code review findings (prioritized)

### P0 — must fix before next real-money use / before calling a strategy validated

**P0-1  Unauthenticated, CSRF-able live control API**
- `src/dashboard/server.py:141-185`: `DASHBOARD_TOKEN` is optional; when unset there is **no auth**.
- `src/dashboard/api/dashboard.py:489-521`: `POST /api/live/start?symbol=...` takes query params; no CSRF token, no Origin/Sec-Fetch-Site check, no nonce.
- Arm/Disarm was removed; `start_live` no longer requires Arm. UI's `window.confirm` is client-side only.
- Cross-site `<form method=POST>` from any page visited by the operator can hit `http://127.0.0.1:8123/api/live/start?...&mode=live` and start real orders (and `/api/live/stop` can stop loops). `paper/replay?fresh=true` can also clear/rewrite the main-root ledger if live data isn't present.
- Current `.env` at review did **not** set `DASHBOARD_TOKEN`; server binds localhost but DNS rebinding / cross-site form posts reach it.
- Fix: make auth fail-closed (require `DASHBOARD_TOKEN`), verify `Origin`/`Sec-Fetch-Site`/custom CSRF header, validate Host; don't default API `mode` to live; keep Arm or require a server-side confirmation nonce. Document in `.env.example`/README.

**P0-2  Research Gate is in-sample and uncorrected for multiple testing**
- `scripts/experiment_gate.py:100-123`: metrics read only `report["splits"]["full"]`; criteria `:187-198` never touch dev/val.
- `research/experiments.jsonl`: cumulative trial count ~53,966; 85 rows contain 16 PASS/63 REJECT; `research/**/*.csv` alone has tens of thousands of rows. No criterion uses trial count.
- Implied t-stat from reported avg R/p05 is ~2.0–2.9; across ~54k trials this is expected noise. Current BTC/ETH n=34–37 and XAUT n=60–79 cannot support a trial-adjusted conclusion.
- Gate record stores no data root, coverage, config hash, git SHA or exchange-info hash; root defaults can silently differ.
- Fix: pre-register a true holdout / quarterly walk-forward; freeze params; require val n≥15–20 and val avg R>0; apply White/SPA or deflated Sharpe/trial-adjusted threshold; record root+coverage+hashes+SHA; never call a Gate PASS "validated".

**P0-3  Execution state integrity around Stop / restart / rejected orders**
These are stronger than ordinary code smells; each can cause real unmanaged risk or wrong PnL.

- **Stop while an entry is pending / fill-protection window**: `LiveLoop.stop()` (`src/execution/live_loop.py:638-651`) only stops thread/join/snapshot; it does not cancel a pending entry or wait for fill+OCO. `_on_exit` only stops loops (`src/dashboard/server.py:364-374`). A real pending entry can fill with no loop/no OCO; the mode lock can then let Paper Live start because the loop is no longer running.
- **OCO is not idempotent**: `ExecutionRunner.reconcile/on_bar` sets `needs_protect` when ledger has no `protected.ok`; `_protect_open` (`execution_runner.py:395-425`) places OCO **before** writing `record_protected`. Crash/disk error/restart between the two can place a second OCO; a leftover sell-stop/TP leg can open an opposite position. Verified with a read-only probe (1 existing OCO + missing protected -> 2 placements).
- **Rejected/failed entry leaves a zombie `submitted`**: `_maybe_enter` records `submitted` before calling broker (`execution_runner.py:354-359`); if broker returns None/raises, no cancelled/failed record (`:366-378`). `open_state()` then returns the dead `execution_ref`; `has_decision` blocks that decision; next accepted order's fill/exit can be attributed to the wrong intent/SL/TP; restart reconcile can block forever.
- **Reconcile cannot replay fills/exits while loop was down**: `reconciler.py:25-42` compares only current broker position vs ledger; `submitted`+broker position is not recorded as filled; `filled`+broker flat returns `missing_position` and blocks permanently. `closed_trades()` can drop the trade and actual audit loses it. No UI endpoint to resolve/reconcile.
- **Stop erases the evidence of open/pending state**: `stop_live` pops both registries (`live_loop.py:825-831`); `/api/live` only reads registries. So after Stop, the "Loop stopped — position still open" warning cannot be seen; and if the worker is still alive after join timeout (`stop` returns `stopping=true`), `stop_live` still unregisters it; a new Start can be admitted while old worker may still place orders.
- **Paper restart with an open position** similarly hits `missing_position` forever (paper broker flat after restart); `reset_paper_state` does not clear `paper_live/`.
- Fix priority: cancel/await pending on Stop or refuse Stop; idempotent OCO using active-orders check; cancel/failed-record on broker reject; reconcile from broker trade history; retain stopped sessions/position state and block mode switch while unresolved; do not unregister while stopping; add failure-injection tests.

**P0-4  Gate/live data roots are inconsistent**
At review time:
- Gate/research roots: BTC ~720d, XAUT ~254d (not 720d), ETH 720d; Gate ledger doesn't record root.
- Live root `data/live_fut_15m`: BTC 34,793 observations (~360d), XAUT 24,555 (~254d), **ETHUSDT only 37 observations (~1.5d)**; history last bar 2026-12-22 20:15 UTC vs wall 2026-12-23 00:28 UTC; ETH history had 69,778 bars.
- Gate reports therefore do not reproduce against the live root. Record/verify roots and coverage; rebuild a consistent 720d live-root dataset or make live explicitly run from the research root; do not claim Gate metrics equal the live dataset.

**P0-5  Paper Live stale-history deadlock — found and fixed during review (`3dcf28c87`)**
At review time Paper sessions (BTC/XAUT/ETH) showed `cycles=0` after 8+ minutes, with `paper_equity refresh=cycle` every 15s. Root cause: `_paper_tick` required a local closed bar at wall-clock `ts` **before** calling `cycle_fn`; `cycle_fn` (via `ensure_history`) is what fetches missing history. With history stale (20:15) and wall time 00:28, the strategy never got a chance to fetch; `cycle_due` stayed true forever.
Fix: run `cycle_fn` first when `cycle_due`, then reload `load_klines` and feed the bar to `runner.on_bar`. Tests 249 pass. **The running server must be restarted**; current server was still old at review.

### P1 — high-value correctness / safety / data risks

**P1-1  Email safety and delivery**
- `_SENT` is marked before SMTP send (`order_email.py:341-357`); a transient failure burns the alert forever; no retry/outbox.
- `notify_order_intent` fires for every selected ENTER even when the runner will skip for size/min-qty/block; body has runner context but subject still says ORDER ENTER.
- `_notify_order_intent` for Live calls `broker.mark_price()` before the post-cycle `runner.on_bar` submission (`live_loop.py:453-478,564-572`); `mark_price` uses ticker HTTP with up to ~30s timeout — a slow ticker can delay entry. Use last known/entry reference, or alert after submission; never let email path perform exchange I/O in the trading loop.
- `_send_sync` calls `smtplib.SMTP/SMTP_SSL` with no explicit `ssl.create_default_context()`; subagent probe found default context can be unverified before `login` — fix TLS context.
- Hard-coded recipient fallback (`_DEFAULT_TO`) and optional `SMTP_TO`; misconfiguration could send live order plans to the wrong inbox. Require explicit `SMTP_TO`/`EMAIL_TO` in production; hard-coded fallback only for this operator.
- No UI email health (configured/last sent/last error/retry); failures invisible except app log. 
- Alert content is good: mode badge, plan, sizing, current price, evidence, not-fill notice; escaped HTML; async thread; no secrets logged.

**P1-2  Live accounting / risk**
- Live exit fee sums only closing trades; entry commission and non-QUOTE commission asset (BNB discount) not handled; paper includes both sides → live R can be overstated and not comparable to paper.
- `get_avg_entry_price`/margin client cache keyed only by rounded net qty; close/reopen same qty can reuse stale average price; fill entry then wrong PnL/audit.
- `cap_usdt` > equity: risk base = cap, so actual risk % is larger than chosen `risk_pct`; no warning; no aggregate open-risk / daily-loss cap across symbols; 3 symbols can each risk full base; risk max 100% accepted.
- Risk/cap UI state is memory-only (resets on reload); no dollar risk/qty/notional in start confirmation; blank cap start shows only "Start Live to fetch…" no pre-start dollar preview.
- Alert/risk current price: Live uses mark price; Paper "Current price" is decision close; label should say so (UX), not a bug.

**P1-3  Gate statistics / costs**
- No OOS; bootstrap is i.i.d. trade bootstrap (ignores regimes/clustering); `quarter_ratio` is unweighted sign count, 0.5 threshold, no min trades/quarter; no standard PF/DD/bootstrap/quarter criteria; no max DD; no integrity/gating of open_end/busy; only exchange price-band TP/SL check, not fill feasibility.
- `min_rr_net: 0.0001` in current releases effectively disables the 1.2 net-RR precheck; `review` finds `tp_fail/sl_fail` only price-band legality.
- APR=0 default removes a real Spot Margin cost from Gate; old 10% reports remain legacy; live actual audit does not book interest; `--borrow-apr` path doesn't adjust bootstrap/quarter; keep mandatory stress/actual monitoring.
- Lab scanning is not Gate engine; entry anchoring/gaps differ (lab `e_open` vs Gate signal close); XAUT/ETH lab-vs-Gate mismatch documented; treat lab rankings as non-evidence until exact `research_audit` simulator is used.
- `research/step17` standalone long n≥180: 0 positive configs; high-frequency short candidate `n201 +20.64R` but boot −.1434 -> REJECT. No high-freq long.
- Config drift: research config/value `min_atr_percentile:40` for BTC vs gated live 30 via `--set`; research risk 0.5 vs release 1.0; `.env` data-root / live root vs Gate root; stale docs (README says 244 tests/old metrics/Arm/Disarm/0.5%).

### P2 — UX, workflow, hygiene

- **Stop removes the card**, so open-position/pending warning and stopped-state information disappear; no "Stop all", "flatten", "reconcile", or "return to stopped session".
- `Performance` default is Research; `Actual — live + paper` is an option but not default; paper replay audits and forward Paper Live are both under "Actual (paper)" without origin tag; headers still say "executed fills" / "live only" in places.
- `Performance`/`Audits` symbol lists hardcoded BTC/XAUT (ETH missing); audits cap 200 with no pager/total; no date/session filters; "Run audit" with All silently runs BTC only.
- `Overview` banner uses merged `running` but labels "LIVE READY"; paper running printed as live running if creds present.
- HOLD Strategy checks are shown; ENTER does not show Strategy checks on live card (would be useful).
- Fetch errors on Performance/Audits/Decisions/Data are silent/blank; `api()` assumes JSON; 401/429 text becomes `Unexpected token`; stale/auto-refresh status not explicit.
- Live page current `data root` shows old server; docs conflict.
- No CI; no GitHub workflow; untracked `research/step14_eth_reset/eth_fut_funding_v2.pkl`, `research/step15_sol_reset/sol_features.pkl`; Gate ledger huge; no pre-registration or experiment registry schema version; no test for OCO idempotency, broker reject zombie, down-reconcile, stop pending, CSRF/auth, stale-data paper cycle, paper restart open position.
- `run_paper_replay` writes `mode=paper` ledger/audits into the main root; can mix provenance with Paper Live if `fresh=False`; reset fails when live data exists.
- CSP allows `'unsafe-inline'` script and unused jsdelivr; optional Basic token sits outside rate limiter; X-Forwarded-For trusted blindly; no Cache-Control no-store for live status.

---

## 3. Research report — what we actually know

### 3.1 Current live strategies (released 2026-12-22)

| | BTC `btc_pdva_r1` | XAUT `xaut_pdva_short_r1` | ETH `eth_fund_short_r1` |
|---|---|---|---|
| logic | prior-day VAL sweep long / VAH rejection short; 1h EMA21/55+px55; NY overlap; ATR≥30; 3.5ATR SL / 3R TP | weekday; prior-day VAH rejection short; ATR≥60; no trend; 3.5ATR SL / 3R TP | NY overlap; funding 90e pct>82; 1h EMA21/55+px55; ATR≥15; 4ATR SL / 4R TP; short-only |
| sides | long+short | short-only | short-only |
| n std/noTO | 37/36 | 79/60 | 37/34 |
| net R std/noTO | +24.2/+23.6 | +37.9/+41.2 | +31.7/+31.8 |
| avg R std/noTO | .655/.655 | .479/.687 | .858/.935 |
| PF std/noTO | 2.35/2.06 | 1.80/2.12 | 2.87/2.47 |
| maxDD std/noTO | −5.0/−6.0 | −11.5/−10.6 | −5.5/−6.7 |
| boot p05 std/noTO | .178/.103 | .138/.295 | .294/.224 |
| quarter std/noTO | 8/8, 7/8 | 3/3, 3/3 | 5/8, 5/8 |
| freq | ~1/19.5d | ~1/3.2d (only 254d) | ~1/19d |

All Gate PASS, all **in-sample**; tiny n; no real fill sample; no OOS. BTC long is weaker than short; XAUT/ETH are short-only. XAUT sample is only 254d, not 720d.

### 3.2 Win rate vs R:R vs expectancy vs frequency

For fixed SL=1R, TP=kR, pre-cost expectancy per trade = `p·k − (1−p)`. With 3R break-even p = 25%, 4R p = 20%; current win rates 41–51% are consistent with positive gross expectancy, but costs and path/timeouts reduce net.

Current **avg R is not "TP R"**. `R` is risk unit; `avg R` is net expectancy after costs. Current +0.48–0.86R per trade is already a reasonable result, not "low"; TP/SL is 3:1 / 4:1. `avg R ≥1R` would require a much stronger edge/hit rate and is a poor target; **net R/year, PF, maxDD, bootstrap CI, quarter tail and concentration** are better objectives.

**Frequency is a tradeoff, not a free knob**:
- Current BTC/ETH ~20d/order; XAUT ~4.2d; portfolio across 3 is ~3d but per-strategy target 3–4d is not met.
- 3–4d target n=180–240/720d. Tested high-frequency candidates: no positive long with n≥180; short raw edge avg ~0.1R, PF~1.1, bootstrap negative; exact Gate rejects (`n201` Asia short +20.6R but boot −.143). 3–14d: strong noTO BRK Asia n61 +61R but standard −7R; PDVA both horizons positive but bootstrap −.10 to −.24; no Gate PASS. Do not loosen Gate to force frequency.
- If frequency is a hard requirement, need **more independent setups / more symbols / 1h/5m grids / session events / order-flow**, not lower thresholds; expect lower PF and higher DD.

### 3.3 What is missing: production order-flow / real fill validation
- Research/Paper fills use next 15m open, SL-first, fixed fee/slippage; no queue, spread, partial fill, rejection, latency, market impact, funding/borrow; no L2/trade tape; only OHLCV + taker-buy/CVD + ~30d derived.
- Therefore Paper audit is **forward paper validation**, not a real market check. Current live/Paper actual has no meaningful production sample.
- Next: freeze current strategies; run Paper Live forward (no tuning) with email order-intent; in parallel a **small-cap live shadow** (e.g. cap 500, risk 1% → 1R $5) recording decision→submission→fill→OCO→exit, actual vs reference fill slippage, fees/commission asset, borrow/funding, rejects/partials; kill rule: forward avg R <~50% research or CI includes zero; evaluate at n≥30 AND ≥4 months. Do not tune during the test.

### 3.4 Workflow improvements — research as a scientific process
1. Freeze v1 and pre-register hypothesis/params before OOS; do not count the same data for selection and validation.
2. True walk-forward/holdout; block bootstrap; deflated Sharpe/SPA using full trial ledger; multiple-testing-aware thresholds.
3. Every Gate record: root + coverage + data/config hash + git SHA + exchange-info hash; consistent 720d roots (XAUT/ETH gap).
4. Make lab call exact research_audit simulator; don't trust lab/Gate-mismatched rankings; fix `f_pct90` vs `percentile_90e` feature mismatch; remove lab `e_open` vs Gate close anchoring drift.
5. Cost stress: 2× fee/slippage + mandatory 10–20% APR; actual live interest/fees booking; standard PF/DD/bootstrap; maxDD, concentration, timeout share, open_end, busy share.
6. One variable / hypothesis at a time; log all trials; seed/config snapshots; CI + tests for state machines and failure injection.
7. Separate research demo / paper replay / paper live / live in every label and ledger root.

### 3.5 LLM: where it adds value, where it does not

**Good uses — LLM as analyst/reviewer, not trader:**
- Research copilot: read deterministic diagnostic outputs (Gate tables, bootstrap, quarter distributions, drawdown/concentration, failure traces), propose hypotheses / parameter grids / tests; output schema; no access to holdout; every idea still runs exact Gate; log source; human approval.
- Adversarial reviewer: critique our logic/report for overfitting, data leakage, survivorship, hidden multiple testing, inconsistent definitions; (this review itself is an example of high-value LLM use).
- Ops/daily digest: summarize decision/HOLD/exception/email/ledger state in natural language; explain what changed, which symbols need attention; no authority to order.
- Code review / test generation / migration help: state machine edge cases, property tests, docs consistency.
- Data/research: extract regimes/news context if a clean timestamped data source exists; generate feature ideas for **offline** human validation.

**Poor/unsafe uses:**
- LLM directly generating live order direction/size; free-form "LLM read" in the critical path (non-determinism, cost, latency, prompt injection, unverifiable calibration);
- LLM explaining HOLD when deterministic evidence already exists (current Strategy checks are exact; LLM adds no needed truth);
- LLM tuning on Gate/holdout results; asking it to invent plausible narratives for overfit candidates.

**Proposed architecture:** `LLM research layer` offline → deterministic Gate → frozen release; `LLM ops layer` read-only summaries/alerts; `execution layer` remains 0-LLM deterministic. Guardrails: versioned model/prompt/evidence hash, train-only evidence, no secrets, no direct write to live config; human apply.

---

## 4. Dashboard UX — current verdict and priorities

**Solid:** Paper Live / Live switch with lock while sessions run; separate ledger; HOLD Strategy checks with reason/evidence; clear ACTUAL (live)/(paper) rows and filters; mode badges; risk/cap; paper equity fixed 1000; email HTML; inline explanation.

**Priority UX/safety fixes:**
1. Real-money auth + CSRF + Host/Origin; do not rely on JS confirm; add server-side nonce; show credentials/email health.
2. Keep stopped session evidence (open/pending) after Stop; block mode switch until resolved; add "Stop all"/"Reconcile"/"Flatten" (with explicit confirmation); don't unregister while `stopping`.
3. Dollar risk/qty/notional in Live Start confirm and preview; persist risk/cap; warn cap > equity/high risk; global risk budget.
4. Unambiguous provenance: Paper Live vs paper replay vs Live in Performance/Audits; fix stale headers; default `Actual — live + paper` or explicit; add date/session filter and full pager; include ETH in symbol selectors.
5. Show Strategy checks for ENTER too; errors/staleness (no blank pages); fix overview banner counts; email status/retry; stop-all; next-cycle countdown.
6. Update README/docs (still old: 244 tests, Arm/Disarm, 0.5% default, old metrics) and `config/strategies/README.md`; remove untracked/generated artifacts.

---

## 5. Immediate action list (my recommendation)

**Before next real live start**
- [ ] Set `DASHBOARD_TOKEN` in `.env`; restart; verify `Origin`/CSRF posture; do not expose port publicly.
- [ ] Verify no pending live orders/OCO; fix/guard Stop while pending; add OCO idempotency and broker-reject cancellation; add restart/down-fill reconcile.
- [ ] Restart to load latest (`3dcf28c87`), confirm Paper start cycles immediately even when history is stale; current old server had 3 Paper sessions cycles=0.
- [ ] Confirm live root vs Gate root and ETH observation coverage; do not use Gate numbers as live-root evidence.
- [ ] Freeze current live strategies; no tuning during forward test.

**Next 1–2 weeks**
- [ ] Fix execution integrity P0/P1 tests; email TLS/retry/health; live fee/avg-entry; global risk cap.
- [ ] Pre-register holdout + multiple-testing-aware Gate; record root/hash/SHA; fix lab/Gate engine mismatch; cost stress.
- [ ] Forward Paper Live (and small live shadow) with order-intent email; measure decision→fill, slippage, OCO, fees, actual audit vs paper.
- [ ] Add order-flow/derived features (CVD/taker/OI/basis/large prints) where data coverage exists; multi-symbol/shared-parameter frequency research; don't force frequency.
- [ ] LLM research copilot + adversarial reviewer, read-only; no LLM in order path.

---

## 6. Bottom line

**Current 3 live strategies are good candidates, not validated production strategies.** The hardest problem is not "find a higher win rate" — it is proving a small, trial-adjusted, out-of-sample edge survives real costs and execution. The current system's strongest parts are deterministic decisions, evidence and mode/ledger separation; its weakest parts are real-money auth/state integrity, Gate OOS/selection control, and missing real fill/order-flow validation.

Do not increase frequency by lowering Gate or mixing paper with live evidence. Keep 0-LLM execution, freeze v1, collect forward paper + small live data, and let an LLM help **generate and critique** hypotheses — not trade.

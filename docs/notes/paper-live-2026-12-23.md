# Paper Live — live-page simulation mode (2026-12-23)

## Name

**Paper Live** (UI badge `PAPER LIVE`); the real mode is **Live** (`LIVE · real money`).

Chosen because it is explicit ("paper" = no real orders) while "Live" communicates that it runs the
same live clock/decision/risk path, not a historical replay.

## What Paper Live does

- Same live clock: latest closed 15m bar (15m decision grid).
- Same decision chain: history → observation → strategy decision → selected decision.
- Same risk sizing: `risk_pct`, `cap_usdt`, and paper equity as risk base when cap is blank.
- Same `ExecutionRunner` core, but `PaperBroker`: market orders fill at next 15m open, SL-first,
  fixed SL/TP, fee/slippage from the symbol cost model.
- No Binance credentials, no Arm, no Binance order calls.
- Separate paper ledger: `<data_root>/paper_live/<SYMBOL>/execution/ledger.jsonl`; real live ledger is
  `<data_root>/<SYMBOL>/execution/ledger.jsonl`. They are never mixed.
- Paper fills/positions use the same live-card lane (entry→mark, SL/TP, `unrl R`), lifecycle and
  last-closed summary.
- One session per symbol across both modes: starting Paper while a symbol has a live session (or
  vice versa) is refused; stop it first.
- Paper Live does **not** write execution_outcome_audit yet; the last-closed paper summary comes from
  the paper ledger. The Recent actual audits table is live-only.

## UX / switching

- A compact top **Paper Live / Live** switch:
  - `Paper Live — simulated · no orders` (default; remembered in localStorage)
  - `Live — real money · arm required`
- **Switching only selects the mode for the next Start.** Running sessions keep their own mode;
  the mode bar shows `Paper running: ...` / `Live running: ...`.
- Each symbol card has a mode pill (`PAPER LIVE` / `LIVE`), a subtle left accent, and mode-specific
  actions: `Start Paper` / `Stop Paper`; `Start Live` / `Stop Live`.
- No Arm/Disarm controls: selecting Live means real Start is allowed (credentials required); Start Live still asks for a single real-money confirmation. Paper never needs Arm/credentials.
- Paper cards show a fixed read-only **Paper equity (USDT) = 1000**; Live cards show real-time equity
  read-only. Cap override works in both; risk base = cap if set, else Paper equity 1000 for Paper,
  real equity for Live.
- No separate LIVE ARMED/UNARMED banner; the mode switch + Arm/Disarm control is the status.
  Paper mode hides the Arm row entirely; Live mode shows the compact Arm/Disarm control.
- Stopped sessions of the other mode are hidden when switching; running sessions of both modes remain
  visible with their own badge.

## API

- `GET /api/live` → merged `sessions` (with `mode`), plus `live_sessions`, `paper_sessions`,
  `paper_available`, `modes`.
- `POST /api/live/start?symbol=...&mode=paper&equity_usdt=1000&cap_usdt=...&risk_pct=...`
  starts Paper Live without Arm/Binance credentials.
- `POST /api/live/start?mode=live` starts real live directly when credentials + binding exist (no Arm step).
- `POST /api/live/stop` stops whichever mode owns the symbol.
- Arm/Disarm API routes removed; stop real loops per symbol with `/api/live/stop`. Paper Live sessions are separate.
- `POST /api/paper/replay` remains the historical replay API (not Paper Live).

## Smoke tests

- Direct `LiveLoop(mode="paper")` tick: same cycle, fake hold/enter, paper broker fill/close,
  ledger events `submitted → filled → closed`, separate ledger path; equity 1000.
- Full suite: 245 passed.


## Defaults (2026-12-23 follow-up)

- Default risk % on the Live page = **1.0** (was 0.5); blank risk input falls back to 1.0.
- `config/strategy_decision.yaml` default `risk_pct` = 1.0; live release configs
  (`btc_pdva_r1`, `xaut_pdva_short_r1`, `eth_fund_short_r1`) params.risk_pct = 1.0.
- Top `LIVE ARMED` banner removed; section hints shortened; mode bar reduced to tabs + one hint;
  running-sessions note only appears when sessions are running.


## 2026-12-23 follow-up: no Arm/Disarm gating

- Removed the Arm/Disarm UI row and `/api/live/arm` / `/api/live/disarm` routes.
- Live tab = real mode is allowed when Binance credentials + binding exist; Start Live has one confirmation.
- Paper tab = simulated, no credentials, no Arm.
- API `armed` is a legacy alias of `available`; `arm_required: false`.
- UI default risk %=1.0; release config risk_pct=1.0; `config/strategy_decision.yaml` default risk=1.0.


## Mode switch lock (2026-12-23 final)

- While any `running`/`stopping` session exists (Paper or Live), the Paper Live / Live switch is
  disabled and shows `Stop all sessions to switch mode.`
- Backend enforces the same lock: starting Live while any Paper session runs (or vice versa) is
  refused; stop all sessions first. Sessions of the same mode on other symbols can still be started.
- If a session is already running in a mode, the page auto-selects that mode on load.


## Decision / Performance read model (2026-12-23)

- **Decision layer**: Paper Live and Live share the same history → observation → strategy_decision
  pipeline and the same decision artifacts. Decisions page has no mode flag/filter; a decision is
  mode-agnostic.
- **Execution layer**: mode is provenance and must be kept. Paper Live ledger is separate
  (`paper_live/<SYMBOL>/execution/ledger.jsonl`) for reconciliation/safety; actual audit rows carry
  `mode = paper|live`.
- **Performance / Audits read model**: `basis=actual` now merges live execution audits and Paper Live
  actual rows computed read-only from the paper ledger. Existing mode filters work:
  `actual_all` / `actual_live` / `actual_paper` (API: `basis=actual&mode=live|paper`); rows carry
  `mode` and show `ACTUAL (live)` / `ACTUAL (paper)`.
- `Recent actual audits` on Live page shows both live + paper rows (mode badge); paper closes still
  also appear on the paper card.
- Recommended complexity split: one decision pipeline + one execution core + one unified performance
  read view; a single `mode` provenance on orders/audits; **no mode flag or filter on decisions**.
- Rationale for not removing execution provenance: real broker reconciliation must never see paper
  open/pending records; real vs paper capital/PnL/audit must remain distinguishable.


## 2026-12-23 follow-up: Paper equity fixed

- Paper equity is not editable (no number spinner); fixed 1000 default.
- Risk base precedence is identical to Live: `cap` if set, else Paper equity 1000 (Paper) / real equity (Live).
- No Binance account/equity read is needed or used in Paper Live.

# TODO — BinaryStar（2026-12-24）

> Current snapshot: `exp`, **306 tests passed**, `scripts/config_validate.py` 0 errors / 0 warnings.
> Status: [`docs/IMPLEMENTATION_PROGRESS.md`](docs/IMPLEMENTATION_PROGRESS.md) · workflows:
> [`docs/notes/current-workflows.md`](docs/notes/current-workflows.md) · docs index:
> [`docs/README.md`](docs/README.md).
>
> The previous research-log TODO (2026-12-20) is archived at
> [`docs/archive/TODO-2026-12-20.md`](docs/archive/TODO-2026-12-20.md). It is
> historical only.

## P0 — before trusting real live results

- [ ] **Forward validation / live canary**: accumulate actual closed outcomes
  from live/paper; no verified real-money canary yet.
- [ ] **Margin borrow interest + BNB fee accounting**: not yet in actual audit /
  R. Add collection, accounting and display before trusting actual P&L.
- [ ] **Limit-order real canary**: execution/audit/dashboard support exists;
  real Binance margin limit + cancel + partial-fill + OCO is not canaried.
- [ ] **Pending cancel race / orphan fill reconcile**: covered by unit tests;
  real exchange race is not canaried.
- [ ] **Exit / fill accounting accuracy**: exchange truth for exit price/fee;
  continue fake tests + canary of margin trades / OCO / slippage.
- [ ] **Multi-release real priority**: current bindings have one release per
  symbol; test priority/suppressed with a second research release.
- [ ] **LLM single-run evaluation**: HOLD rate, fill rate, net R, calibration;
  no LLM counterfactual outcome-audit generator yet. Actual execution audits
  already link via `llm_strategy_run:<run_id>`.

## P1 — productisation

- [ ] **Gemini API adapter (Free Tier / multi-provider)**: when adding
  `GEMINI_API_KEY` support alongside DeepSeek:
  - Treat `429 Resource Exhausted` (RPM/TPM/RPD) and HTTP timeouts as a
    non-fatal per-bar skip (`status=error`, logged), **never** crash or stop
    `LiveLoop`, and never require a Dashboard restart.
  - Existing open-position / OCO monitoring must keep running untouched while
    LLM calls are rate-limited; once quota resets (e.g. PT midnight RPD reset),
    the loop recovers automatically on the next cycle.
  - Fail fast on daily quota `429` (do not tight-loop retries); stagger
    multi-symbol calls (e.g. BTC / XAUT spaced by ~10s) to stay well below
    free-tier RPM/TPM limits; configure explicit connect/read timeouts.
- [ ] **Evolution**: not implemented in the current architecture. Use resolved
  **actual** outcome audits; selected counterfactual is only a comparison.
  Do not add automatic prompt/strategy patches before actual data exists.
- [ ] **Unified offline orchestrator**: live loop orchestrates
  history→observation→decision; offline stages are still separate CLIs.
- [ ] **Server-side log pagination / retention** if log volume grows.
- [ ] Optional repeatable browser smoke tests for dashboard.

## P2 — cleanup / tech debt

- [ ] Continue docs hygiene from [`docs/README.md`](docs/README.md); treat
  archived files as read-only and do not resurrect old assumptions.
- [ ] Old workflow/UI screenshots under `docs/notes/evidence/dashboard-v2/`
  are historical evidence only.
- [ ] Optional git-history compression (requires explicit owner approval).
- [ ] Review unused dependencies / dead CSS / legacy helper names before
  deleting; do not change key-era profile identity fields.

## Current baseline (implemented)

- [x] **Canonical data**: `data/live_fut_15m/`, profile `15m_1h_m15`, 15m grid;
  raw history + derived; data root unification.
- [x] **Step2 Observation / 蒸馏**: 8 slices; levels/regime/positioning/cross/
  quality; estimated liquidation clusters.
- [x] **Step4 Python strategy**: deterministic strategy_decision /
  portfolio_decision; current bindings `btc_pdva_r1` and `xaut_pdva_short_r1`.
- [x] **Step2F TimesFM forecast**: input → forecast → evaluation + baseline,
  /tools viewer, on-demand refresh; research only.
- [x] **Execution core**: OrderIntent, DecisionSource, ExecutionRunner, brokers,
  ledger, reconciler, limit/timeout, fixed SL/TP, research/actual audits.
- [x] **Live + Paper Live**: per-symbol LiveLoop, separate paper ledger;
  no Arm/Disarm; explicit per-symbol start.
- [x] **Dashboard**: overview / live / decisions / audits / performance / data /
  logs / tools; Decisions merges LLM proposals via adapter + Source filter;
  LLM detail + submission state.
- [x] **LLM single-run**: frozen input → DeepSeek Flash (thinking high,
  65536 completion) → HOLD/LIMIT → facts/sizing → record; validation advisory;
  user-confirmed live LIMIT → independent OTOCO (LIMIT + qty-matched OCO);
  one run_id one submission (verified no-order `retryable` is the exception).
- [x] **LLM channel=chat_manual**: config default chat_manual + Tools Channel select;
  prepare-chat saves `llm_strategy_chat_request/v1` (same plan/input/messages),
  copy/download bundle → paste reply → import uses same finalize; record
  `transport.kind=chat_manual`, pending request resumable; no API call.
- [x] **Logging + order-intent email**.
- [x] **Tests**: 306 passed (2026-12-24).

## Explicitly not doing / retired

- Daily-loss halt (not part of current semantics).
- Old Sniper/Guardian/LiveRunner/LLM/Step3 observation_read; old dashboard.
- Trailing overlay / partial TP (v1); revisit only as a separate design.

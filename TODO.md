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

- [x] **Gemini API adapter (Free Tier / multi-provider)**: implemented in
  `src/pipeline/llm_strategy/client.py` (`call_gemini`, `call_llm`,
  `LLMRateLimitError`) + `config/llm_strategy.yaml` (`gemini-flash-lite-latest`):
  - `429 Resource Exhausted` (RPM/TPM/RPD) and HTTP timeouts fail fast as
    `LLMRateLimitError` / `LLMClientError` so callers skip the bar
    (`status=error`) without crashing `LiveLoop` or requiring a Dashboard
    restart; existing open-position / OCO monitoring stays untouched and
    auto-recovers on the next cycle once quota resets.
  - **Empirical Free Tier rate-limit notes (measured 2026-12-25 on
    `gemini-flash-lite-latest`, ~23k prompt tokens/call)**:
    - Free Tier rolling **250k TPM** limit triggers `HTTP 429` if ~11 calls
      are fired within 25s, and recovers automatically once the 1-min window
      clears.
    - **Live safety**: 2 symbols/hour (~46k tokens/hour) has **5x+ headroom**
      under 250k TPM; stagger multi-symbol calls by ~10s when integrating
      into `LiveLoop`.
    - **Offline batch eval**: pace calls at **~7s/call** (workers=1) to stay
      under 250k TPM with zero `429`s.
  - **503 resilience**: `call_gemini` retries once after 3s on transient `HTTP 503`
    while keeping `429` strictly fail-fast.
- [x] **Stage 2 — LLM Live DecisionSource & Safe Pending-Order Replacement**:
  - `src/pipeline/llm_strategy/live_decision.py` (`LLMDecisionSource`,
    `LLMLiveCycle`): pre-skips when a position is open, evaluates 1h Light Gate
    (with 4h cooldown) → TimesFM → LLM → `check_live_hard_guard`, wired into
    `LiveLoop` / `start_paper_live` / `start_live` via `strategy_mode="llm"`.
  - `src/execution/execution_runner.py` & `binance_broker.py`: open position
    remains strictly non-replaceable; unfilled pending orders (both own resting
    `limit` and external Binance Limit-only / OTOCO open orders) are cancelled
    only when a newer valid ENTER arrives, followed by an atomic post-cancel
    re-check (`0 position && 0 open orders`, aborting on `filled_during_cancel_race`).
  - Tools OTOCO (`otoco_submit.py`) remains intentionally independent (manual
    user confirmation, no forced coupling with `ExecutionRunner`).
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

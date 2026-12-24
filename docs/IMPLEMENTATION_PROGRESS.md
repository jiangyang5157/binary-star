# Implementation progress — 2026-12-24

> Current implementation snapshot. Code and tests outrank prose. Verified in
> this checkout on branch `exp`: **306 tests passed**, `config_validate` reports
> **0 errors / 0 warnings**. Detailed flow: [notes/current-workflows.md](notes/current-workflows.md).
> Docs index: [README.md](README.md).

## Status at a glance

| Area | Status | What exists now |
|---|---|---|
| Step1 data / history | Implemented | canonical root `data/live_fut_15m/`, profile `15m_1h_m15`, 15m/1h klines + derived (funding, OI, long/short, taker, top); `ensure_history` |
| Step2 Observation (蒸馏) | Implemented | strategy-agnostic 8-slice observation; VP/levels/regime/positioning/cross-asset/quality; optional estimated liquidation clusters |
| Step3 observation_read | **Retired** | code/config removed in legacy cleanup; current `read_mode: none` only |
| Step4 Python strategy | Implemented | deterministic strategy → `strategy_decision`; multi-strategy → `portfolio_decision` with priority/suppressed; current bindings below |
| Step2F TimesFM | Implemented, **research only** | 4 forecast target families, standalone 15m specs, evaluation + strong baselines, on-demand viewer/refresh; no forecast-driven policy/order rule |
| LLM single run | Implemented | one frozen input → one DeepSeek call → HOLD or LIMIT; facts/sizing; validation advisory; Decisions adapter; user-confirmed live LIMIT |
| Execution core | Implemented | `OrderIntent → DecisionSource → ExecutionRunner → Broker → Ledger → Reconcile → outcome audit`; fixed SL/TP OCO, limit pending/timeout, fee/slippage |
| Live / Paper Live | Implemented; **canary pending** | per-symbol `LiveLoop`, real Binance Spot Margin Cross and Paper Live; Paper has separate ledger; no global auto orchestration |
| Audits | Implemented | counterfactual `portfolio_outcome_audit` and actual `execution_outcome_audit`; performance research/actual; LLM actual audit links by decision_ref |
| Dashboard | Implemented | `/overview`, `/live`, `/decisions`, `/audits`, `/performance`, `/data`, `/logs`, `/tools`; Decisions has Source filter and LLM adapter |
| Notifications | Implemented | ENTER order-intent HTML + plain-text email for Live and Paper Live |
| Logging | Implemented | JSONL `data/logs/app.jsonl`, flow/run/request filtering, `/logs` + CLI |
| Research harness / Gate | Implemented, **in-sample** | `scripts/research_audit.py`, `scripts/experiment_gate.py`, experiment ledger `research/experiments.jsonl`; no true OOS validation |
| Evolution | **Not implemented** | old evolution code removed in cleanup; must consume actual outcome first; no automatic prompt/strategy patch |
| Offline orchestrator | Partial | live loop orchestrates history→observation→decision; offline stages are separate CLIs |

## Current live bindings (config/strategy_decision.yaml)

| Symbol | release | strategy | priority | order types |
|---|---|---|---:|---|
| BTCUSDT | `btc_pdva_r1` | `btc_pdva` | 10 | market |
| XAUTUSDT | `xaut_pdva_short_r1` | `xaut_pdva_short` | 10 | market |

- ETHUSDT was removed from live bindings on 2026-12-24; ETH data/instruments remain research-only.
- `max_positions: 1`, `selection: priority`; one position per symbol.
- `read_mode: none` for current bindings.

## Data / research state

- Canonical root: `data/live_fut_15m/`; research root: `data/research/`.
- Current data counts read on 2026-12-24: BTCUSDT 69,549 observations
  (2024-12-26 23:45 → 2026-12-24 04:45 UTC), XAUTUSDT 24,562 observations
  (2026-04-09 13:45 → 2026-12-24 06:15 UTC).
- Raw 15m/1h counts on 2026-12-24: BTC 71,156 / 17,789; XAUT 26,178 / 6,544.
- These counts are local runtime state; commands and layout are canonical, exact
  counts should be re-read from `/api/data` or files.

## LLM single-run — implemented v0/v1 state

- Entry: `/tools` → “LLM 单次策略” (section order LLM → TimesFM → Position
  size). Channel defaults to `config/llm_strategy.yaml channel` (chat_manual);
  both LLM and TimesFM Symbol selects default to BTCUSDT with no blank option.
- Input: Step2 8 slices + 48×1h + 32×15m recent bars + four Step2F targets
  (q10/q50/q90 display units) + account context + provenance/hash.
- Model: `deepseek-flash`, temperature 0, `thinking: enabled`,
  `reasoning_effort: high`, `max_output_tokens: 65536`. The one-input high vs
  max check is [exp-llm-strategy-thinking-ab.md](notes/exp-llm-strategy-thinking-ab.md).
- Output: `HOLD` or one LIMIT (`side`, `limit_price`, `stop_loss`, `take_profit`,
  `valid_for_hours`) + short rationale + record-only `confidence` (0–1,
  self-reported; validator reads it neither for presence nor range, not used
  for sizing/filtering/gating). No qty or risk fields from the model.
- Validation: JSON/structural checks and warnings are advisory; facts/sizing
  still computed when order numbers are parseable; values are never auto-edited.
- Sizing: Tools inputs `Risk %` (default 1.0) and `Cap USDT` (default 500, required) are
  frozen into `account_context.risk_pct / cap_usdt`; `risk_budget =
  cap_usdt * risk_pct / 100`. Deterministic `preview_sizing`; fee from
  `config/execution.yaml`; ticket qty = runner qty. No single-run account
  sizing config block.
- Live submission: explicit UI modal confirm → independent margin OTOCO
  (`working LIMIT` + post-fill OCO at TP/SL) sent by `otoco_submit.py`.
  `workingQuantity = pendingQuantity = ticket.qty`; it does not use LiveLoop,
  ignores existing broker positions, and does not write the live ledger.
  One `run_id` submits at most once (submission-file guard; verified no-order
  `retryable` rejection is the exception). Record path:
  `<root>/<SYM>/llm_strategy_run/` and `llm_strategy_submission/`.
- Decisions page: read-only adapter adds LLM rows with raw `LIMIT/HOLD`,
  Source filter and LLM-specific detail. The OTOCO ticket keeps
  `decision_ref=llm_strategy_run:<run_id>` and its state in the submission
  record; it is not yet part of `execution_outcome_audit`.
- Prompt: `config/prompts/llm_strategy_v1.md`, tightened 2026-12-24
  (research-only/human-process meta text removed).
- **chat_manual channel (implemented 2026-12-24)**: config `channel: chat_manual`
  default; UI Channel can switch to API. Preparing a chat request
  saves `llm_strategy_chat_request/v1` (same input/messages/prompt hashes) and
  never calls the API; the page offers copy/download of a prompt bundle,
  a paste textarea and import. No provider/model label fields are shown:
  any LLM can be used; chat records expose `model.id = chat_manual` and
  `model.configured_model` only as provenance. The import uses the same
  `finalize_model_response` → record schema with `transport.kind =
  chat_manual` and `usage: null`. No harness-specific interface is used.
- The Live submit strip shows the frozen `risk` and `cap` values only; qty is
  shown in the sizing preview and is recalculated by `preview_sizing` at
  submission time using the same account_context.

## Audit / evaluation state

- **Research**: `portfolio_outcome_audit` — selected-decision counterfactual,
  `basis=selected_decision`, `counterfactual=true`; fixed SL/TP simulation, no
  order-management state.
- **Actual**: `execution_outcome_audit` — built from actual ledger fills/exits,
  `basis=executed_order`; paper and live are separate.
- `execution_outcome_audit.source_key` is the submitted execution's
  decision_ref. For LLM manual submissions this is
  `llm_strategy_run:<run_id>`, matching the Decisions page key.
- Dashboard `/api/audits` and `/api/performance` support research/actual/mode
  views; LLM actual audits show a `LLM single-run` source label. No LLM
  counterfactual outcome-audit generator exists yet.
- LLM forward quality evaluation (HOLD rate, fill rate, net R, calibration) is
  **not implemented**.

## Evolution and open gaps

### Not implemented / deferred

- **Evolution loop**: no active prompt/strategy evolver in the current
  architecture. Design rule: use resolved **actual** outcome audits; do not
  train/evaluate solely on selected counterfactual results.
- True out-of-sample validation and real-money canary: no completed forward
  validation; Gate is in-sample.
- Live canary for limit orders, cancel/partial-fill/OCO race, margin borrow
  interest + BNB fee accounting.
- Multi-release real priority test (current one release per symbol).
- LLM single-run quantitative evaluation and an LLM-specific counterfactual
  audit; independent OTOCO submissions keep fill state in the submission
  record and are not yet wired into `execution_outcome_audit`.
- Unified offline orchestrator for all stages (live loop is orchestrated;
  offline stages are separate CLIs).
- Dashboard security hardening beyond localhost.

### Known operational notes

- No global daily-loss halt / flatten-all; Stop does not close an open position.
- Dashboard has no Arm/Disarm step; live Start is per symbol, gated by available
  Binance credentials and explicit UI confirmation. Server restart stops
  in-memory loops.
- An unresolved pending/position blocks same-symbol restart/mode switch.
- Paper Live uses the same decision/risk path but a separate paper ledger and
  never sends Binance orders.

## Current test / command checks

```bash
python3 -m pytest -q          # 306 passed, 5 warnings (2026-12-24)
python3 scripts/config_validate.py   # errors=0 warnings=0
```

## Recent implementation timeline

- **2026-12-19/20** — Step1/2/4 data & decision plane, execution core, fixed
  SL/TP, portfolio decision/audit, Paper phases, legacy cleanup.
- **2026-12-21/22** — live rollout groundwork, 15m profile lock, strategy resets,
  BTC PDVA / XAUT PDVA short bindings, limit-order research + execution tests,
  dashboard Strategy checks.
- **2026-12-23** — state-integrity fixes, canonical data-root unification,
  Paper Live, unified actual performance, order-intent email, full code review.
- **2026-12-24** — TimesFM Step2F forecast layer + evaluation + on-demand
  viewer/refresh, Step2 estimated liquidation clusters, LLM single-run v0,
  thinking budget fix, prompt tightening, user-confirmed live LIMIT submission,
  Decisions adapter, docs refresh, channel=chat_manual (API and chat share the
  same prompt/input/validator/record).

For the full commit-level history use `git log`; this file tracks current
capability, not every research experiment.

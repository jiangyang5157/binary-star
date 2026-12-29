# BinaryStar Documentation Index

> Last reviewed: **2026-12-29** (post Live Neural Flow HUD, `BTCFDUSD` 0% Maker routing, Prompt symmetry fix & incremental JSON cache).
> Precedence when docs conflict: **code & tests → `README.md` + `IMPLEMENTATION_PROGRESS.md` + `notes/current-workflows.md` → topic design docs**.

## Read First

| Document | What it answers |
|---|---|
| [../README.md](../README.md) | Project overview, active LLM architecture, configs, Dashboard & CLI commands |
| [IMPLEMENTATION_PROGRESS.md](IMPLEMENTATION_PROGRESS.md) | What is implemented today, module layout, verified status, and open post-10d items |
| [notes/current-workflows.md](notes/current-workflows.md) | End-to-end data flow: Step1 → Step2 → Light Gate → TimesFM → LLM → Hard Guard → Execution → Audits |
| [../TODO.md](../TODO.md) | Active post-10-day roadmap and completed P0/P1/Wave/Refactor history |

## Active Topic Docs (`docs/notes/`)

### Data & Step2 Observation
- [notes/data-layout-2026-12-22.md](notes/data-layout-2026-12-22.md) — canonical data root (`data/live_fut_15m/`) layout
- [notes/decision-grid.md](notes/decision-grid.md) — canonical 15m/1h profile (`15m_1h_m15`) & cutoff alignment
- [notes/design-step2-observation.md](notes/design-step2-observation.md) — strategy-agnostic Step2 Observation 8-slice schema
- [notes/design-liquidation-estimates.md](notes/design-liquidation-estimates.md) — estimated liquidation clusters inside Step2
- [notes/evidence/step2-structure/README.md](notes/evidence/step2-structure/README.md) — Step2 structure visual evidence

### Step2F TimesFM Forecast
- [notes/design-step2f-forecast.md](notes/design-step2f-forecast.md) — ForecastInput / Forecast contracts & content-addressed keys
- [notes/design-timesfm-system-integration.md](notes/design-timesfm-system-integration.md) — four-layer boundary & allowed uses
- [notes/design-timesfm-result-summary.md](notes/design-timesfm-result-summary.md) — capability summary & evaluation schema
- [../research/forecast_eval/README.md](../research/forecast_eval/README.md) — offline TimesFM evaluation report

### LLM Strategy, Execution & Live Operations
- [notes/design-llm-strategy-single-run.md](notes/design-llm-strategy-single-run.md) — LLM input/output contract, validator, facts, sizing, `chat_manual`, independent OTOCO
- [notes/exp-llm-strategy-thinking-ab.md](notes/exp-llm-strategy-thinking-ab.md) — reasoning effort benchmark notes
- [notes/order-management-architecture.md](notes/order-management-architecture.md) — `OrderIntent` / `DecisionSource` / `ExecutionRunner` / `Broker` / `ExitPolicy` / `ExecutionLedger`
- [notes/live-operations.md](notes/live-operations.md) — safe live operation checklist
- [notes/multi-symbol-live.md](notes/multi-symbol-live.md) — per-symbol independent `LiveLoop` model
- [notes/ux-observable-pipeline-design.md](notes/ux-observable-pipeline-design.md) — observable pipeline UX design (Phases 1–3 implemented: `pipeline_trace`, `one_shot`, animated `.strat-pipe` & Live Neural Flow)
- [notes/paper-live-2026-12-23.md](notes/paper-live-2026-12-23.md) — isolated Paper Live mode
- [notes/order-email-2026-12-23.md](notes/order-email-2026-12-23.md) — ENTER order-intent email notifications
- [notes/performance-metrics.md](notes/performance-metrics.md) — Net R, PF, Max DD, actual vs counterfactual definitions
- [notes/design-evolution-layer.md](notes/design-evolution-layer.md) — v2 Evolution Layer (MFE/MAE telemetry, 7-dim attribution, 0-LLM A/B proposals, human-gated YAML apply & rollback)
- [notes/logging-design.md](notes/logging-design.md) — structured JSONL logging (`data/live_fut_15m/logs/app.jsonl`)

## Historical Reviews & Samples (Read-Only)

- [reviews/full-project-code-review-2026-12-23.md](reviews/full-project-code-review-2026-12-23.md) — pre-LLM code review snapshot
- [reviews/state-integrity-and-root-unification-2026-12-23.md](reviews/state-integrity-and-root-unification-2026-12-23.md) — data root unification record
- `samples/` — rendered Live & Paper order-intent email samples (pre-LLM archives removed from working tree; preserved in Git history)

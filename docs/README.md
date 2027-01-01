# BinaryStar Documentation Index

> Last reviewed: **2027-01-01** (`v27.1.1` — all active docs audited & distilled against live `develop`/`main` codebase; obsolete pre-LLM reviews removed).
> Precedence when docs conflict: **code & tests → `README.md` + `IMPLEMENTATION_PROGRESS.md` + `notes/current-workflows.md` → topic docs**.

## Read First

| Document | What it answers |
|---|---|
| [../README.md](../README.md) | Project overview, Pure-LLM architecture, quick start, Dashboard 8 views & CLI commands |
| [IMPLEMENTATION_PROGRESS.md](IMPLEMENTATION_PROGRESS.md) | What is implemented today, module layout, verified baseline (`523 passed`), and open items |
| [notes/current-workflows.md](notes/current-workflows.md) | End-to-end data flow: Step1 → Step2 → Light Gate → TimesFM → LLM → Hard Guard → Execution → Audits |
| [../TODO.md](../TODO.md) | Active post-10-day roadmap and completed P0/P1/Wave/Refactor history |

## Active Topic Docs (`docs/notes/`)

### Data & Step2 Observation
- [notes/data-layout-2026-12-22.md](notes/data-layout-2026-12-22.md) — canonical `data/live_15m_1h/` layout, `scan_json_dir` cache & safe GC
- [notes/decision-grid.md](notes/decision-grid.md) — active `15m_1h` profile & three-cadence contract (`1h` strategy / `15s` execution / `15m` audit)
- [notes/design-step2-observation.md](notes/design-step2-observation.md) — strategy-agnostic Step2 Observation 8-slice schema
- [notes/design-liquidation-estimates.md](notes/design-liquidation-estimates.md) — estimated liquidation clusters inside Step2
- [notes/evidence/step2-structure/README.md](notes/evidence/step2-structure/README.md) — Step2 structure visual evidence

### Step2F TimesFM Forecast
- [notes/design-step2f-forecast.md](notes/design-step2f-forecast.md) — ForecastInput / Forecast contracts & content-addressed keys
- [notes/design-timesfm-system-integration.md](notes/design-timesfm-system-integration.md) — four-layer boundary & allowed uses
- [notes/design-timesfm-result-summary.md](notes/design-timesfm-result-summary.md) — capability summary & evaluation schema
- [../research/forecast_eval/README.md](../research/forecast_eval/README.md) — offline TimesFM evaluation report

### LLM Strategy, Execution, Dashboard & Ops
- [notes/design-multi-timeframe-architecture.md](notes/design-multi-timeframe-architecture.md) — `15m_1h` vs `1h_4h` inheritance, unified `v3` `decision_posture` & exit-matrix empirical laws, dual-process isolation & invariants
- [notes/design-llm-strategy-single-run.md](notes/design-llm-strategy-single-run.md) — `LLMStrategyInput/v1`, `HOLD | LIMIT | MARKET` output, validation/Hard Guard, `chat_manual`, manual OTOCO
- [notes/exp-llm-strategy-thinking-ab.md](notes/exp-llm-strategy-thinking-ab.md) — reasoning effort benchmark notes (`high` vs `max`)
- [notes/order-management-architecture.md](notes/order-management-architecture.md) — `OrderIntent` / `DecisionSource` / `ExecutionRunner` / `Broker` / `ExitPolicy` / `ExecutionLedger`
- [notes/live-operations.md](notes/live-operations.md) — safe live operation checklist (3-symbol active core, recovery, optional stablecoin routing)
- [notes/multi-symbol-live.md](notes/multi-symbol-live.md) — per-symbol independent `LiveLoop`, `Enable/Disable` toggle & concurrency model
- [notes/paper-live-2026-12-23.md](notes/paper-live-2026-12-23.md) — isolated Paper Live mode
- [notes/ux-observable-pipeline-design.md](notes/ux-observable-pipeline-design.md) — read-only `pipeline_trace` & `one_shot` contracts, `.strat-pipe`, Live Neural Flow HUD
- [notes/order-email-2026-12-23.md](notes/order-email-2026-12-23.md) — ENTER, lifecycle (`FILLED / ONE-SHOT +1R / CLOSED`), and Daily Health Digest emails
- [notes/performance-metrics.md](notes/performance-metrics.md) — Net R, Net USDT, `Actual — Live` vs `Paper` vs `LLM Audit (live_loop)`
- [notes/design-evolution-layer.md](notes/design-evolution-layer.md) — v2 Evolution Layer (MFE/MAE telemetry, 7-dim attribution, 0-LLM A/B proposals, human-gated YAML apply)
- [notes/logging-design.md](notes/logging-design.md) — structured JSONL logging (`data/live_15m_1h/logs/app.jsonl`) & `/logs` deep-links
- `samples/` — rendered Live & Paper HTML email previews

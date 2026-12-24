# BinaryStar documentation index

> Last reviewed: **2026-12-24**.
> When docs conflict, use this precedence: **code/tests → README.md +
> IMPLEMENTATION_PROGRESS.md + current-workflows.md → design docs → archive**.

## Read first

| Document | What it answers |
|---|---|
| [README.md](../README.md) | Project entry point, commands, current snapshot |
| [IMPLEMENTATION_PROGRESS.md](IMPLEMENTATION_PROGRESS.md) | What is implemented today, what is not, known gaps |
| [notes/current-workflows.md](notes/current-workflows.md) | Data → 蒸馏 → TimesFM → decision → execution → audit; live; LLM single-run; auxiliary/alt flows |
| [reviews/full-project-code-review-2026-12-23.md](reviews/full-project-code-review-2026-12-23.md) | Last full project review and R&D report |
| [reviews/state-integrity-and-root-unification-2026-12-23.md](reviews/state-integrity-and-root-unification-2026-12-23.md) | Canonical data root, state-integrity fixes |

## Current topic docs

### Data and Step2 Observation / 蒸馏

- [notes/data-layout-2026-12-22.md](notes/data-layout-2026-12-22.md) — canonical paths, `data/live_fut_15m/` + `data/research/`
- [notes/decision-grid.md](notes/decision-grid.md) — canonical 15m grid; profile `15m_1h_m15`
- [notes/design-step2-observation.md](notes/design-step2-observation.md) — Step2 Observation v1 (core spec is current; some legacy sections are marked)
- [notes/design-liquidation-estimates.md](notes/design-liquidation-estimates.md) — optional `liquidation_estimates` inside Step2
- [notes/evidence/step2-structure/README.md](notes/evidence/step2-structure/README.md) — Step2 evidence

### Step2F TimesFM forecast

- [notes/design-step2f-forecast.md](notes/design-step2f-forecast.md) — forecast layer, specs, artifact/key/version boundary
- [notes/design-timesfm-system-integration.md](notes/design-timesfm-system-integration.md) — four-layer boundary and allowed uses
- [notes/design-timesfm-result-summary.md](notes/design-timesfm-result-summary.md) — forecast artifact boundaries and capability summary
- [../research/forecast_eval/README.md](../research/forecast_eval/README.md) — evaluation results and caveats
- [../research/forecast_eval/timesfm_capability_summary.json](../research/forecast_eval/timesfm_capability_summary.json) — machine-readable capability summary

### Python decision / execution / live

- [notes/order-management-architecture.md](notes/order-management-architecture.md) — OrderIntent / DecisionSource / Runner / Broker / Ledger boundaries
- [notes/live-operations.md](notes/live-operations.md) — operate live safely
- [notes/multi-symbol-live.md](notes/multi-symbol-live.md) — per-symbol loops
- [notes/paper-live-2026-12-23.md](notes/paper-live-2026-12-23.md) — Paper Live mode
- [notes/order-email-2026-12-23.md](notes/order-email-2026-12-23.md) — order-intent email
- [notes/performance-metrics.md](notes/performance-metrics.md) — R, actual vs counterfactual
- [notes/logging-design.md](notes/logging-design.md) — structured run logs

### LLM single-run

- [notes/design-llm-strategy-single-run.md](notes/design-llm-strategy-single-run.md) — input/output contract, facts, prompt, live submission, Decisions adapter
- [notes/exp-llm-strategy-thinking-ab.md](notes/exp-llm-strategy-thinking-ab.md) — one-input high vs max reasoning check
- `config/prompts/llm_strategy_v1.md` — current prompt
- `config/llm_strategy.yaml` — current model/thinking/sizing config

### Audit and evaluation

- [notes/performance-metrics.md](notes/performance-metrics.md) — metric definitions
- [notes/current-workflows.md](notes/current-workflows.md) — research vs actual audit flow and LLM audit linkage
- [notes/research-harness.md](notes/research-harness.md) — offline research harness and Gate
- [../research/experiments/README.md](../research/experiments/README.md) — experiment ledger

### Research history (not current live policy)

- `research/step4/README.md`, `research/step5/README.md`, `research/step6/README.md` … `research/step17_btc_hf/README.md`
- [notes/main-branch-vp-reference.md](notes/main-branch-vp-reference.md) — read-only old-main reference
- [notes/strategy-reset-2026-12.md](notes/strategy-reset-2026-12.md), [notes/xaut-strategy-reset-2026-12.md](notes/xaut-strategy-reset-2026-12.md)

## Historical / superseded (do not use as current behaviour)

These files are retained for auditability; their banners and dates give the
context. They are **not** the current implementation description.

- [notes/dashboard-10-roadmap.md](notes/dashboard-10-roadmap.md) — pre-live dashboard roadmap
- [notes/live-a-design.md](notes/live-a-design.md) — 2026-12-19 P0 design (Arm/30m text is historical)
- [notes/live-rollout-plan-2026-12-21.md](notes/live-rollout-plan-2026-12-21.md) — old rollout plan
- [notes/design-step4-interface-contract.md](notes/design-step4-interface-contract.md) — early Step4 interface contract
- [notes/design-step4-strategy-decision.md](notes/design-step4-strategy-decision.md) — early `vp_regime` design
- [notes/execution-actual-v1.md](notes/execution-actual-v1.md) — pre-Live-A execution record
- [notes/legacy-cleanup-audit-2026-12-19.md](notes/legacy-cleanup-audit-2026-12-19.md) — legacy cleanup inventory
- [notes/step1-4-review-2026-12-19.md](notes/step1-4-review-2026-12-19.md) — pre-execution review
- [notes/step4-btc-v1.md](notes/step4-btc-v1.md), [notes/step4-xaut-v1.md](notes/step4-xaut-v1.md) — old 30m candidate baselines
- [notes/main-vp-research.md](notes/main-vp-research.md) — old VP experiments
- [notes/data-cleanup-2026-12-21.md](notes/data-cleanup-2026-12-21.md) — old cleanup record
- [notes/docs-research-tidy-2026-12-21.md](notes/docs-research-tidy-2026-12-21.md) — docs tidy snapshot
- [../TODO.md](../TODO.md) — current TODO only; older running log is
  [archive/TODO-2026-12-20.md](archive/TODO-2026-12-20.md)

## Archive

- [archive/README-2026-12-22.md](archive/README-2026-12-22.md) — old root README snapshot
- `archive/legacy-2026-12/` — pre-cleanup code/design/experiment docs. Read-only.

## Documentation rules

1. A current doc says its date and whether it describes implementation or design.
2. Do not update historical numbers just to make them look current; add a banner
   and link to the current doc.
3. Every current feature should have: entry point, artifact path/key, who writes
   it, who consumes it, and whether it can reach live orders.
4. “Implemented” means code + tests exist. “Canary pending” means code exists
   but no real-money validation has been performed.

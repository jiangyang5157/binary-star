# Evolution Layer Design (v2 — 2026-12-27)

> **Philosophy**: Audit-driven, 0-LLM A/B verified, human-gated evolution.
> **Core Principle**: Eliminate statistical leaks across 4 isolated layers (**Config/Gate → Objective Context → Execution/Exit → Model**) without ever turning the strategy System Prompt into ad-hoc rule spaghetti.

---

## 1. Purpose (What Evolution Actually Solves)

The Evolution Layer decomposes trading performance into **4 orthogonal error sources**:

1. **Filter / Timing Error (Light Gate)**: Is Light Gate filtering dead chop, or missing high-ATR directional moves?
2. **Decision Error (LLM + Context)**: Across which symbols, triggers, regimes, sessions, order types (`LIMIT` vs `MARKET`), and sides (`LONG` vs `SHORT`) does the LLM show real positive expectancy?
3. **Exit Structure Error (One-Shot ExitPolicy)**: Are SL trades wrong immediately (`MFE < 0.3R`), or reaching `+0.8R–+1.0R` before reversing? Does One-Shot capture trend tails or cut them too early?
4. **Execution Leak (Actual vs Counterfactual)**: On the exact same `decision_ref`, how much R is lost or gained between counterfactual 15m simulation and real Binance fills (entry slippage, fee drag, unfilled limits, and `MANUAL` closes)?

---

## 2. Clean v2 Telemetry & Data Inputs (No Legacy Baggage)

| Source | Path | Role in Evolution |
|---|---|---|
| **Light Gate Telemetry** | `<DATA_ROOT>/<SYM>/evolution/gate_events.jsonl` | Permanent 1-line JSONL log of every Light Gate hit, miss, and cooldown (replaces rotating logs; enables opportunity-cost checks) |
| **LLM Strategy Runs** | `<DATA_ROOT>/<SYM>/llm_strategy_run/*.json` | Full frozen input, `light_gate`, `decision`, `facts`, `hard_guard`, `config_fingerprint` |
| **LLM Counterfactual Audits** | `<DATA_ROOT>/<SYM>/llm_outcome_audit/*.json` | 15m One-Shot replay with native `mfe_r`, `mae_r`, `time_to_mfe_bars`, `capture_ratio`, `attribution`, `config_fingerprint` |
| **Actual Execution Audits** | `<DATA_ROOT>/<SYM>/execution_outcome_audit/*.json` + `paper_live/` | Real Binance & Paper fills/exits with native `mfe_r`, `mae_r`, `entry_slippage_r`, `config_fingerprint` |
| **Raw Micro History** | `<DATA_ROOT>/<SYM>/history/15m.jsonl` | On-the-fly MFE/MAE backfill, 0-LLM A/B replay, and 24h forward excursion after `HOLD` / Gate misses |
| **Generation Ledger** | `<DATA_ROOT>/evolution/generations.jsonl` | Exact history of every applied proposal, `before/after` config fingerprint, A/B proof, and byte-exact rollback snapshots |

---

## 3. Outputs (`<DATA_ROOT>/evolution/<cycle_id>/`)

Running `python3 scripts/evolution_run.py` is **100% read-only** and writes three artifacts:

1. **`report.md`**: Executive scorecard, Config Generation comparison, 7-dimension attribution tables (enforcing **`n < 15 → LOW_N / INSUFFICIENT_SAMPLE`** guard), Actual vs Counterfactual Execution Leak & Manual Intervention delta, MFE/MAE exit forensics, and 24h Opportunity Cost check.
2. **`snapshot.json`**: Full structured metrics payload for programmatic inspection.
3. **`proposals.json`**: Typed YAML patch proposals, each carrying an exact **0-LLM deterministic A/B replay proof** (using `src/execution/bar_simulator.py` on persisted `llm_strategy_run` decisions).

Optional `--with-llm-review` appends a read-only quant auditor narrative (zero write authority).

---

## 4. Action Tiers & Hard Safety Boundaries

| Tier | Mechanism | Allowed Scope | Guardrails |
|---|---|---|---|
| **Level 0 (Read-Only)** | `scripts/evolution_run.py` | Analysis, 0-LLM A/B replay, Markdown report, optional read-only LLM review | Zero mutation of configs, prompts, or live state |
| **Level 1 (Human-Gated YAML Apply)** | `scripts/evolution_apply.py <cycle_id> <proposal_id> --execute` | Allowlisted YAML configs **only**: `config/llm_strategy.yaml`, `config/execution.yaml`, `config/instruments.yaml` | Defaults to `--dry-run` unified diff; runs canonical YAML schema validation; refuses `advisory_low_sample` without `--force-low-sample`; snapshots pre-change file for `--rollback` |
| **Level 2 (Offline Blind A/B)** | `scripts/eval_llm_strategy.py` | L2 Context ablation & L4 underlying LLM model upgrades | Requires 60–100 point offline blind A/B benchmark before manual promotion |
| **Level X (Hard Forbidden)** | Enforced in `src/evolution/applier.py` | Auto-editing `config/prompts/*.md`, auto-editing `src/*.py`, unattended live config mutation | Raises `PermissionError` on any non-allowlisted target |

---

## 5. Operator Commands

```bash
# 1. Run read-only Evolution diagnostics & 0-LLM A/B proposal engine
python3 scripts/evolution_run.py
python3 scripts/evolution_run.py --days 14 --print-report
python3 scripts/evolution_run.py --with-llm-review   # optional read-only LLM narrative

# 2. Inspect generated proposals & preview exact YAML diff (dry-run default)
python3 scripts/evolution_apply.py --list latest
python3 scripts/evolution_apply.py latest <proposal_id>

# 3. Apply after human review (validates YAML, saves snapshot, logs Generation)
python3 scripts/evolution_apply.py latest <proposal_id> --execute

# 4. View applied generations or rollback byte-for-byte
python3 scripts/evolution_apply.py --history
python3 scripts/evolution_apply.py --rollback <apply_id> --execute
```

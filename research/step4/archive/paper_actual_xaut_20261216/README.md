# Archived old paper actual — XAUT 2026-12-16 (NOT live)

This was a **paper** execution from an earlier paper-replay QA run, not a real live order.

- `execution_ref`: `ex_138fc1de54580368`
- `decision_ref`: `2f9e43ec54ae`
- `mode`: `paper`
- XAUT SHORT, qty 0.012, entry 3676.0, exit 3605.628572, TP, +1.954109R
- exit timestamp: `1797435900000` (2026-12-16 15:45 UTC / 2026-12-17 04:45 NZ)
- source: canonical ledger + execution_outcome_audit were showing this old paper actual alongside real-live goals, causing confusion.

Archived from `data/XAUTUSDT/execution/ledger.jsonl` and `data/XAUTUSDT/execution_outcome_audit/20261216T030000Z_a1a53b9890be.json` on 2026-12-19; canonical actual/ledger now start clean for real live. Research `strategy_decision` / `portfolio_outcome_audit` artifacts are untouched.

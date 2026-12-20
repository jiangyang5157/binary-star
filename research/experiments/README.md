# Phase 2 experiments ledger / hard gate

- Ledger: `research/experiments.jsonl` (append-only; includes a seeded historical baseline of 31,689 saved exploration CSV rows; approximate/lower-bound, includes copied families).
- Gate: `scripts/experiment_gate.py` — deterministic, no LLM, no live.
  - runs `research_audit` at standard 72h AND `--timeout-hours 0`;
  - requires TP/SL `PERCENT_PRICE_BY_SIDE` exceedance == 0 using exchangeInfo snapshot;
  - bootstrap 5th percentile of mean R (after interest) > 0;
  - quarter positive ratio >= 0.5; n >= 30; net R after interest > 0; standard net R > 0;
  - appends `verdict`, criteria, metrics, `cumulative_n_trials` to ledger.
  - `--borrow-apr` default 0.10 (sensitivity estimate, not booked interest).
- 2026-12-21 XAUT Trend B candidates (3R/4R/6R) all **REJECT**:
  - 4R: n25 <30, bootstrap p05 <0 (standard n49, net after-interest +14.1R; no-timeout n25, net after-interest +9.4R; both PF>1.2);
  - 6R: n27 <30, bootstrap p05 <0;
  - 3R: n41 but bootstrap p05 <0, quarter ratio 0.667.
- Therefore XAUT Trend B does not pass the gate; XAUT remains paused; VAL = C; BTC is the only live candidate.
- Gate reports are in `research/experiments/2026-12-21/`.

# Canonical Data Layout & Retention (`data/live_fut_15m/`)

> Synced: **2026-12-30** · Configured via `config/system.yaml -> data.root` (gitignored).

## Directory Structure

```text
data/live_fut_15m/
├── ROOT_MANIFEST.json               # Root profile & freeze metadata
├── live_presets.json                # Per-symbol enabled/risk/cap state
├── live.lock / forecast.lock        # Cross-process fcntl locks
├── logs/app.jsonl                   # Structured JSONL logs (10 MB × 10 rotating backups)
├── paper_live/<SYM>/execution/      # Isolated Paper Live ledger (never mixed with Real Live)
├── forecast_input/<spec_id>/*.json  # Regenerable TimesFM input snapshots (4 active 1h specs / symbol)
├── forecast/timesfm3_mlx_research/  # Regenerable TimesFM forecast outputs (GC-managed)
└── <SYM>/                           # BTCUSDT | ETHUSDT | SOLUSDT | XAUTUSDT | ZECUSDT
    ├── history/                     # Compact Parquet raw OHLCV, funding, OI, L/S, taker
    ├── observation/                 # Step2 Observation JSON cache (regenerable; GC-managed)
    ├── llm_strategy_run/            # LLM strategy decision runs (live_loop, api, chat_manual)
    ├── llm_strategy_submission/     # Independent manual OTOCO submissions from /tools
    ├── llm_outcome_audit/           # Counterfactual 15m audits of LLM runs (One-Shot ExitPolicy)
    ├── execution/ledger.jsonl       # Real Live append-only execution ledger
    └── execution_outcome_audit/     # Actual executed trade audits
```

## I/O & Retention Rules

- **Incremental JSON cache**: high-volume artifact directories (`llm_strategy_run`, `llm_outcome_audit`, `execution_outcome_audit`) are read via `src/store/io.py:scan_json_dir()` keyed by `(st_mtime_ns, st_size)` so repeated Dashboard/Runner scans stay O(1) incremental.
- **Safe GC (`scripts/data_gc.py`)**: dry-run by default; `--execute` prunes old `observation/` and expired/orphan `forecast/` + `forecast_input/` caches while hard-protecting `history/`, `execution/`, `paper_live/`, `llm_strategy_*`, `*_audit/`, and `logs/`.
- **Automated weekly GC**: scheduled via macOS `launchd` (`scripts/ops_schedule.py`, Sundays 04:00, `--keep-days 180`) so 6-month offline A/B evaluations stay fast while preventing unbounded disk growth.

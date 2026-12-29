# Timeframe Profile & Cadence Contract (`15m_1h_m15`)

> Synced: **2026-12-30** · Configured in `config/system.yaml` (`data.root: data/live_fut_15m`, `data.profile: 15m_1h_m15`) and `config/timeframes/15m_1h_m15/profile.yaml`.

## Active Cadence Split

BinaryStar uses one unified data root and timeframe profile across Live, Paper Live, Audits, and Offline Evaluation, split cleanly into three cadences:

| Layer | Cadence | Purpose |
|---|---|---|
| **Strategy Evaluation** | **`1h` macro bar** | History refresh → Step2 Observation (`15m` micro + `1h` macro + `4h` HTF) → Light Gate (`2×macro` ORDER / `2×macro` HOLD cooldown) → TimesFM 3.0 → LLM → Hard Guard |
| **Live Execution Heartbeat** | **`15s` fast loop** | Fill detection, OCO protection verification, pre-fill TP invalidation (`cancel_pending_on_tp_hit`), and **One-Shot ExitPolicy v2** (`+1.0R` partial + BE) |
| **Paper / Counterfactual Replay** | **`15m` closed bars** | Deterministic chronological replay for `PaperBroker`, `llm_outcome_audit`, and offline A/B (`scripts/eval_llm_strategy.py`) |

## Strict Isolation Invariants

- **Zero lookahead**: every Observation, TimesFM forecast, and LLM input is strictly anchored to closed bar cutoff `cutoff_ms` (`bar_open_ms + bar_ms`).
- **One profile per data root**: `ROOT_MANIFEST.json` locks `data/live_fut_15m/` to `15m_1h_m15`. Never mix artifacts from different timeframe profiles into the same data root.

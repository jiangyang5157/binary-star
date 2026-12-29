# Paper Live — Live-Page Simulation Mode

> Synced: **2026-12-30** · Code: `src/execution/paper_broker.py`, `src/execution/live_loop.py`, `src/execution/live_registry.py`.

## Role

**Paper Live** (`PAPER LIVE`) simulates the exact same Pure-LLM decision, Light Gate, Hard Guard, risk sizing, and One-Shot ExitPolicy path as **Real Live**, without requiring Binance credentials or placing real orders.

## Behavior & Isolation

- **Same live clock & decision pipeline**: runs history refresh → Step2 Observation → Light Gate → TimesFM → LLM (`config/llm_strategy.yaml`), tagged `transport.mode = "paper"` so Paper and Real Live cooldowns and `LLMDecisionSource` never cross-contaminate.
- **Same risk sizing & exit semantics**: uses `risk_pct` (default `1.0%`), `cap_usdt` (else fixed Paper equity `1000 USDT`), and `PaperBroker` with symbol cost model + 15m chronological bar replay (including `cancel_pending_on_tp_hit` and One-Shot ExitPolicy v2).
- **Separate ledger**: writes strictly to `data/live_fut_15m/paper_live/<SYMBOL>/execution/ledger.jsonl`, fully isolated from Real Live (`data/live_fut_15m/<SYMBOL>/execution/ledger.jsonl`).
- **Mode switch lock**: Real Live and Paper Live cannot run simultaneously; stop all active sessions and resolve pending/open orders before switching modes.
- **No Binance keys required**: Paper Live works out of the box with only an LLM API key.

## API & Analytics

- `GET /api/live` returns active mode `sessions` plus `live_sessions`, `paper_sessions`, `presets`, and `account`.
- `POST /api/live/start` and `POST /api/live/start-all` accept `mode=paper|live` (skipping disabled symbols on `start-all`).
- `/performance` & `/audits` isolate `Actual — Live` (`basis=actual&mode=live`, default), `Actual — Paper` (`basis=actual&mode=paper`, derived read-only from the paper ledger), and `LLM Audit` (`basis=llm`, `live_loop` default).
- Audit precedence in `src/audit/store.py`: `live execution_outcome_audit > paper_live > llm_outcome_audit`.

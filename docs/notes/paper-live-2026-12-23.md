# Paper Live — Live-Page Simulation Mode（2026-12-26 Synced）

## Name & Role

**Paper Live** (`PAPER LIVE`) simulates the exact same Pure-LLM decision, Light Gate, Hard Guard, risk sizing, and One-Shot ExitPolicy path as **Real Live** (`LIVE · real money`), without touching Binance credentials or placing real orders.

## Behavior & Isolation

- **Same live clock & decision pipeline**: refreshes history → Step2 Observation → Light Gate → TimesFM → LLM strategy (`config/llm_strategy.yaml`), tagged with `transport.mode = "paper"` so Paper and Real Live LLM runs never cross-contaminate each other's cooldowns or `LLMDecisionSource`.
- **Same risk sizing & exit semantics**: uses `risk_pct` (default `1.0%`), `cap_usdt` (if set, else fixed read-only Paper equity `1000 USDT`), and `PaperBroker` with symbol cost model + 15m chronological bar replay (`_paper_tick()` replays all unseen closed bars before checking `has_open_position_fn()`).
- **Separate ledger**: Paper Live writes strictly to `data/live_fut_15m/paper_live/<SYMBOL>/execution/ledger.jsonl`, completely isolated from Real Live (`data/live_fut_15m/<SYMBOL>/execution/ledger.jsonl`).
- **Mode switch lock**: Paper Live and Real Live cannot run simultaneously across symbols; stop all active sessions before switching modes.
- **No Arm/Disarm gate**: Real Live requires Binance credentials + explicit confirmation (`Start Live` / `Start All`); Paper Live requires neither.

## API & Analytics Read Model

- `GET /api/live` returns merged `sessions` plus `live_sessions`, `paper_sessions`, `presets`, and `account`.
- `POST /api/live/start` (`mode=paper|live`) and `POST /api/live/start-all` (`mode=paper|live`) start Paper or Real Live loops in `strategy_mode="llm"`.
- `POST /api/live/stop` and `POST /api/live/stop-all` stop sessions cleanly.
- **Unified `/performance` & `/audits` views**: `basis=actual` supports `mode=live` (`Actual — Live`, default), `mode=paper` (`Actual — Paper`, derived read-only from the paper ledger via `_paper_live_actual_payloads()`), and merged `Live + Paper`, while preserving strict `mode` provenance (`actual` vs counterfactual `llm_outcome_audit`).
- Audit precedence in `_audit_map()`: `live execution_outcome_audit > paper_live > llm_outcome_audit > legacy portfolio_outcome_audit`.

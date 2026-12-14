# BinaryStar

Deterministic crypto trading engine. The LLM is a **market reader**, not a
calculator: it classifies the regime and stance; every price, order and exit is
computed in Python.

## Flow

```mermaid
flowchart LR
    D["① data"] --> F["② distill"]
    F --> S["②.5 snapshots"]
    S --> R["③ LLM read"]
    R --> ST["④ strategies"]
    ST --> A["⑤ arbitration"]
    A --> X["execution<br/>ExitPolicy"]
    X --> B["Binance"]
```

## Quick start

```bash
pip install -e .
cp .env.example .env          # BINANCE_API_KEY, BINANCE_API_SECRET, DEEPSEEK_API_KEY

python -m src.pipeline.run XAUT --strategies vp_trend,vp_range   # one decision (dry-run)
python -m src.backtest.history XAUT --days 30                    # data
python -m src.backtest.audit XAUT --strategies vp_trend,vp_range --all
python -c "import uvicorn; from src.dashboard.server import app; uvicorn.run(app, host='127.0.0.1', port=8090)"
```

## Layout

- `config/` — system / distill / execution / visual + prompts + strategies + symbols
- `src/pipeline/` — data → distill → chart → read → arbitrate → run
- `src/strategies/` — `vp_trend`, `vp_range`
- `src/execution/` — exit policy, executor, loop, gate, live runner
- `src/backtest/` — history, features, simulator, runner, llm_compare, audit, evolve, sweep
- `src/dashboard/` — FastAPI dashboard (the old UI shell, fed by the new API)
- `storage/prod/<SYMBOL>/` — `history/` `reads/` `runs/` `audit/` `evolution/` `backtest/`

## Docs

- [`docs/operations.md`](docs/operations.md) — runbook + config quick reference
- [`docs/data-sop.md`](docs/data-sop.md) — storage data SOP
- [`docs/architecture.md`](docs/architecture.md) — architecture + work log + backlog
- [`docs/legacy-retirement.md`](docs/legacy-retirement.md) — retirement record + rollback tag

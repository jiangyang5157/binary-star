# BinaryStar

A deterministic crypto trading engine. The LLM is a **market reader**, not a
calculator: it classifies the regime and stance; every price, order and exit is
computed in Python.

## How a decision is made

```mermaid
flowchart LR
    D["① data<br/>1h + 15m klines"] --> F["② distill<br/>features + regime"]
    F --> S["②.5 snapshots<br/>charts + text"]
    S --> R["③ LLM read<br/>macro + micro"]
    R --> ST["④ strategies<br/>vp_structure / value_fade"]
    ST --> A["⑤ arbitration<br/>highest RR"]
    A --> X["execution<br/>executor + ExitPolicy"]
    X --> B["Binance"]
```

1. **Data** — collect/standardize 1h + 15m klines into a durable archive
   (`storage/prod/<SYMBOL>/history/`).
2. **Distill** — indicators, volume-profile structure, 12 regime booleans and
   derived values into a `FeaturePack`.
3. **Snapshots** — candlestick/VP chart PNGs plus a text panorama.
4. **LLM read** — one call returns `{macro, micro, reasoning}` (+ confidence):
   `macro` = regime, `micro` = stance.
5. **Strategies** — each strategy consumes the read + features, self-validates,
   and emits at most one `Action` (`OrderPlan`).
6. **Arbitration** — drop HOLD, keep the highest RR (strategy-led direction;
   strategies gate themselves on the macro regime).
7. **Execution** — risk-based sizing, OTOCO limit entry (market entry + a
   protective OCO), then an `ExitPolicy` state machine manages
   breakeven / trailing / partial TP.
8. **Evidence** — backtest / audit / evolution run over the cached reads.

## Quick start

```bash
pip install -e .
cp .env.example .env          # BINANCE_API_KEY, BINANCE_API_SECRET, DEEPSEEK_API_KEY

# one pipeline decision (dry-run)
python -m src.pipeline.run XAUT --strategies vp_structure,value_fade

# data + cached reads + audit
python -m src.backtest.history XAUT --days 30
python -m src.backtest.llm_compare XAUT --strategies vp_structure,value_fade --stride 1 --all
python -m src.backtest.audit XAUT --strategies vp_structure,value_fade --all

# dashboard (overview / live loop / decisions / performance / run / tools)
python -c "import uvicorn; from src.dashboard.server import app; uvicorn.run(app, host='127.0.0.1', port=8090)"
```

## Layout

| Path | Contents |
|---|---|
| `config/` | `system.yaml` / `distill.yaml` / `execution.yaml` / `visual.yaml`, `prompts/market_read.md`, `strategies/<name>/config.yaml`, `symbols/<SYMBOL>.yaml` |
| `src/pipeline/` | data → distill → chart → read → arbitrate → `run` |
| `src/strategies/` | `vp_structure`, `value_fade`, and the `Action`/`OrderPlan` contract |
| `src/execution/` | exit policy, guardian adapter, executor, loop, gate, live runner |
| `src/backtest/` | history, features, simulator, runner, llm_compare, audit, evolve, sweep |
| `src/dashboard/` | FastAPI dashboard (the old UI shell, fed by the new API) |
| `storage/prod/<SYMBOL>/` | `history/` `reads/` `runs/` `audit/` `evolution/` `backtest/` |

## Docs

- [`docs/architecture.md`](docs/architecture.md) — architecture + work log + backlog.
- [`docs/config-map.md`](docs/config-map.md) — what each config file does and how it loads/merges.
- [`docs/operations.md`](docs/operations.md) — runbook: init, decisions, audit/evolve/sweep, live loop.
- [`docs/data-sop.md`](docs/data-sop.md) — storage data SOP: adding history/reads, frozen window, cost, recovery.
- [`docs/legacy-retirement.md`](docs/legacy-retirement.md) — legacy code deletion inventory and rollback.

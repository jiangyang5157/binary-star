# BinaryStar

[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)

A deterministic crypto trading engine. The LLM is a **classifier**, not a calculator: it only picks a *direction* and a *strategy template*; every price and every veto is computed in Python. This makes the system stable — an LLM can't hallucinate an order.

## How a trade is decided

```mermaid
flowchart LR
    Sniper["Sniper<br/>9 signals / confluence gate"] --> Classifier["LLM Classifier<br/>direction + template"]
    Classifier --> Geometry["Deterministic geometry<br/>entry / TP / SL"]
    Geometry --> Veto["Deterministic veto<br/>5 layers"]
    Veto --> Confidence["4-factor quality score"]
    Confidence --> Executor["Order Executor + Guardian"]
    Executor --> Binance["Binance"]
```

1. **Sniper** scans 2-minute pulses; a confluence engine wakes the pipeline.
2. **Classifier** (1 LLM call, JSON mode) outputs `{direction, template, thesis}` — never a price.
3. **Geometry builder** deterministically derives `entry / take_profit / stop_loss` from the observation, anchors, ATR and hard constraints (order physics, entry proximity, minimum RR).
4. **Veto chain** blocks bad plans with 5 deterministic layers:
   - `V1 DATA` — telemetry present and finite
   - `V2 GEOMETRY` — a verifiable geometry exists
   - `V3 FLOW` — direction must not oppose strong CVD flow
   - `V4 STRUCTURE` — entry within `max_entry_distance_atr`
   - `V5 ENERGY` — template must fit the regime (trend / squeeze / chaos)
5. **Confidence** is a 0–100 score over 4 factors (RR quality, anchor/shield, data completeness, temporal sanity). NEUTRAL scores 0.

### Strategy templates

| template | when it fits |
|---|---|
| `dle_mean_reversion` | ranging / no strong trend; fade back toward the value-area opposite boundary |
| `pullback` | strong trend; limit entry on a pullback to a structure node |
| `hit_and_run` | chaos; short-lived reaction from a liquidation cluster |

## Order management

| Phase | Mechanism |
|---|---|
| Entry | OTOCO — atomic limit entry with nested TP/SL |
| Protection | Guardian OCO — every position wrapped in TP + SL |
| Breakeven | Fee-aware partial close at `rr_target` — SL never moves |
| Exit ladder | TP-relative levels — partial TP close, SL locked forward |
| Trailing | Dynamic trailing SL as ladder levels fire (never loosens) |

## Evolution

Offline: sessions are audited, the Evolver proposes config patches (numeric thresholds) and prompt refinements (classifier / binary_star). A mutable-key whitelist and write-before-backup guard against hallucinated changes.

## Installation

```bash
pip install -e .
cp .env.example .env   # add BINANCE_API_KEY, BINANCE_API_SECRET, DEEPSEEK_API_KEY
```

## Commands

### Dashboard

```bash
python src/dashboard/server.py -p data/prod            # http://127.0.0.1:8080
python src/dashboard/server.py -p data/prod --port 8080 --host 127.0.0.1
```

### Sessions

```bash
python run.py session --symbol BTC -p data/prod
python run.py session --symbol XAUT --write_status -p data/prod   # with dashboard polling
```

### Sniper

```bash
python run.py sniper --symbol BTC,XAUT --llm -p data/prod         # monitor + AI
python run.py sniper --symbol XAUT --trade -p data/prod           # full auto-trading
python run.py sniper --symbol BTC --trade 1000 --risk-per-trade 0.01 -p data/prod
```

### Backtest

```bash
python run.py backtest-run --symbol BTCUSDT --timestamp "2025-06-15T14:30:00Z" -p data/prod
python run.py backtest-run --symbol XAUTUSDT --start T-7d --samples 20 -p data/prod
```

### Audit & Evolution

```bash
python run.py audit -p data/prod                                  # batch audit all sessions
python run.py audit -f sessions/BTCUSDT_20250615.json --force -p data/prod
python run.py evolution --symbol BTC --samples 20 -p data/prod
python run.py patch -f proposals/proposal_20250615.json --symbol XAUT
```

### Data utilities

```bash
python scripts/clean_version_artifacts.py -p data/prod -v 26.7.13 --dry-run   # preview
python scripts/clean_version_artifacts.py -p data/prod -v 26.7.13            # delete
python scripts/clean_neutral_sessions.py -p data/prod --dry-run
python scripts/archive_sessions.py -p data/prod -v 26.7.13
```

## Data & backtest (v3)

The v3 pipeline keeps its durable dataset under `storage/prod/<SYMBOL>/`:
`history/` (klines) + `reads/` (cached LLM market reads, keyed by feature
content) + `backtest/` (feature cache, analysis). The backtest window is
frozen in `reads/_window.json`, so appending new data only adds new decision
points — existing reads are reused at zero cost.

See [`docs/operations.md`](docs/operations.md) for the runbook,
[`docs/data-sop.md`](docs/data-sop.md) for the add-data procedure, and
[`docs/architecture-v3.md`](docs/architecture-v3.md) for the v3 architecture.

## Architecture notes

- [`docs/architecture.md`](docs/architecture.md) — strategy, gate, workflow, risk management, audit, evolution, and operational notes.
- [`docs/config-map.md`](docs/config-map.md) — what each of the 4 YAML configs does, who reads it, and the load/merge order.
- [`docs/architecture-v3.md`](docs/architecture-v3.md) — the v3 pipeline (data → distill → LLM read → strategies → arbitration) and its backlog.
- [`docs/operations.md`](docs/operations.md) — v3 runbook: init, daily decisions, audit/evolve/sweep, dry-run loop.
- [`docs/data-sop.md`](docs/data-sop.md) — storage data SOP: adding history/reads, frozen window, cost, recovery.
- [`docs/legacy-retirement.md`](docs/legacy-retirement.md) — legacy code deletion inventory, order, and verification.

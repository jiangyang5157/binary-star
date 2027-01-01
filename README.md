# BinaryStar

**Rule-free LLM trading intelligence, wrapped in a deterministic mathematical & execution exoskeleton.**

Most "AI trading bots" fall into one of two traps: either they dump raw candles into an LLM and hope for the best, or they hardcode brittle indicator rules and slap a chat UI on top.

**BinaryStar takes a fundamentally different split:**
- **Python never writes directional entry rules.** Instead, it prepares zero-lookahead market structure, runs local **TimesFM 3.0** volatility/range forecasts, enforces strict pre-trade math rails, and manages exchange execution with fail-closed safety.
- **The LLM focuses purely on synthesis and judgment**—reading structured market facts, defaulting to `HOLD`, and emitting explicit `LIMIT` or `MARKET` trade plans with full rationale only when risk/reward is clear.
- **Try the entire live engine with zero capital risk**: **Paper Live** runs the exact same live clock, LLM brain, TimesFM forecasts, and exit manager as **Real Live**—no Binance API keys required to get started.

---

## Why BinaryStar Is Worth Trying

### 1. Pure-LLM Decision Engine (`Default to HOLD`)
- **Zero-lookahead 8-slice Market Observation (Step2)**: Computes multi-timeframe (`15m` micro + `1h` macro + `4h` rolling summary) trend, momentum, volatility, volume profile (POC/VAH/VAL), structure/levels, estimated liquidation clusters, futures positioning (funding, OI, taker flow), and cross-asset context (`BTC` / `XAUT`).
- **Profile-Driven Light Gate (Token & Chop Filter)**: Deterministic Python gate with macro-bar outcome-aware cooldown (`2×` macro bars after an `ORDER`, `2×` after a `HOLD` with fresh breakout/volume-surge bypass) skips dead sideways chop before spending an LLM call.
- **Native Reasoning LLM + Stateless Failover + Hard Guard**: Uses **Gemini Flash** (`thinking: high`, structured `responseSchema`, unified universal `llm_strategy_v3.md` with per-profile `decision_posture: balanced | strict` and orthogonal `payload_profile: compact_b` [-42% prompt tokens + price-unit TimesFM spans], 429 fail-fast, 5xx/timeout retry) with optional **per-call automatic fallback to DeepSeek** (fails over only for that single call on transient 5xx/timeout/429 errors, then automatically tries Gemini first again on the next bar). Every order must pass a deterministic **Hard Guard** (`fee_r <= 0.25`, `rr_gross >= 1.0`, fee/slippage-adjusted `rr_net >= 1.15`, stop/limit distance caps, `MARKET` staleness TTL, `LIMIT` validity ceiling (`24× macro`), Decimal lot sizing & `MIN_NOTIONAL`) before touching a broker.

### 2. Local TimesFM 3.0 Risk Forecasting (Zero Cloud Cost)
- Runs Google's **TimesFM 3.0** locally on Apple Silicon (MLX) via a lazy persistent **warm worker** (`src/pipeline/forecast/warm_worker.py`) that stays hot across symbols and auto-exits after 10 minutes idle to free GPU memory.
- Forecasts **24h & 72h realized volatility and price-range quantiles** (not brittle point price targets) so the LLM understands expected expansion/compression regimes.
- **1-file symbol expansion**: The 4 production 1h forecast specs (`log_range24`, `log_range72`, `log_rv24`, `log_rv72`) are synthesized dynamically for any symbol registered in `config/instruments.yaml`.

### 3. Two-Speed Execution & One-Shot ExitPolicy v2
- **Decoupled 1h strategy / adaptive `15s idle · 5s active` execution**: Each symbol runs an independent `LiveLoop` with an **adaptive `15s` idle / `5s` active heartbeat** and a non-blocking `async_cycle` worker so fill detection, OCO protection, and exit management never stall behind TimesFM or LLM latency.
- **Evidence-driven One-Shot ExitPolicy**: Avoids continuous tight trailing stops that choke healthy pullbacks. Once unrealized profit reaches **`+1.0R`**, the `5s` active heartbeat triggers **at most once per trade**:
  1. Closes **`70%`** at market to bank core profit;
  2. Moves Stop Loss to **`entry + 0.15R`** (covering round-trip fees);
  3. Lifts the remaining `30%` runner's Take Profit to **`max(original_tp, 2.0R)`**.
  - State is persisted in an append-only ledger so restarts never double-trigger.
- **Pre-fill TP invalidation (`cancel_pending_on_tp_hit`)**: Automatically cancels an unfilled `LIMIT` entry if price reaches `take_profit` before filling (across Real Live, Paper Live, and counterfactual replay)—preventing catching a falling knife after the target move already played out.

### 4. Fail-Closed Exchange Safety & Stablecoin FX Routing
- **Binance Cross Margin hardened**: Deterministic `clientOrderId` (`bs_<ref>`) + `AmbiguousOrderError` query recovery, signed fill & dust reconciliation, multi-layer OCO protection with emergency market-close fallback, and clean stop semantics (`Stop` cancels unfilled limits without touching open positions or exchange OCOs).
- **2-line `USDT → FDUSD / USDC` execution mapping**: Keep all signals & derivatives data on deep `USDT` perpetuals while optionally routing real execution to `FDUSD` (0% Maker fee) or `USDC` via a live FX bridge + `0.5%` depeg circuit breaker (`config/instruments.yaml`).
- **4-Layer Audit-Driven Evolution**: Built-in counterfactual (`llm_outcome_audit`) and actual (`execution_outcome_audit`) audits let you improve the system systematically (**Config/Gate → Context → Execution/Exit → Blind A/B Model upgrades**) without turning your prompt into spaghetti rules.

### 5. All-in-One Local Dashboard (8 Views)
Run everything visually at `http://127.0.0.1:8123`:
- **`/overview`**: Real-time **Live Neural Flow** topology HUD scoped exclusively to currently running symbols—compact Telemetry Ribbon (`Live Equity`, `Open PnL`, `Session / 7D / All` Running Net, `Active Risk`), glowing SVG neural pipeline (`Feed → Gate → TimesFM → Active Model [FLASH-LITE/GEMINI] → Running Symbol Pods` with ATR% Volatility Energy Rail, cooldown pills, Precision Telemetry Rail for active trades, and embedded neon sparklines), a read-only sidebar & tab-title timeframe badge (`15m/1h` or `1h/4h`), and a compact **Running Telemetry Strip** (rounded-join cumulative R curve + interactive per-symbol hover filter), with live macro countdown rings and one-click deep-link to `/live#sym-<SYMBOL>`.
- **`/live`**: Switch between **Paper Live** and **Real Live**, toggle individual symbols **`Enable / Disable`** in place (disabled symbols are skipped by **`Start All`** and hidden from `/overview`), save per-symbol `Risk %` & `Cap USDT`, and monitor the global macro countdown, streamlined 6-node `.strat-pipe` pipelines, and unified Precision Telemetry Rail risk/reward lanes.
- **`/tools`**: Trigger on-demand LLM Single Runs (`api` or copy/paste `chat_manual` with any external LLM), inspect TimesFM 1h risk charts, calculate position size, or submit explicit-confirm manual OTOCO tickets.
- **`/decisions` & `/audits`**: Streamlined decision & audit logs with **bidirectional deep-links** (`Inspect LLM Decision →` / `View in Audits →`), Hard Guard validation, two-leg One-Shot exit timelines, and on-demand counterfactual `llm_outcome_audit`.
- **`/performance`**: Live-first (`Actual — Live` default) KPIs, shaded cumulative curve, dynamic **By Symbol** Net R attribution bars, `TP / BE / SL / MANUAL` composition, One-Shot rate, and `LLM Audit` isolated to `live_loop` by default (with an optional `+ Single Run` toggle).
- **`/data` & `/logs`**: Live Runtime Brain config inspector (incl. `USDT → FDUSD` execution mapping), pipeline freshness health, and searchable structured JSONL logs (default `1h` window + 10s auto-refresh pill toggle).

### System Architecture

```mermaid
flowchart TD
    subgraph S1["1. Strategy Flow · 1h Macro Async Worker"]
        H["Step1 · Market History\n15m & 1h klines + funding, OI, L/S, taker + cross-assets"]
        O["Step2 · Observation\nZero-lookahead 8-slice structure, VP, levels, liq clusters"]
        LG{"Light Gate\nATR pct >= 30% · Cooldown 2h/2h\nVA / Breakout / Surge / VolExp"}
        SKIP1(["Skip Cycle\n0 TimesFM · 0 LLM Tokens"])
        TFM["Step2F · TimesFM 3.0 Local MLX\n1024x1h -> 24h & 72h range & vol quantiles"]
        LLM["LLM Strategy Engine\nGemini Flash / DeepSeek · llm_strategy_v3 (compact_b)\nOrthogonal obs + 2D bars + HTF + TimesFM spans + fees"]
        VAL["Structural Validation + Facts & Sizing\nGeometry · Non-crossing LIMIT · Risk-based qty"]
        HG{"Hard Guard\nValid shape · rr_net >= 1.15\nfee_r <= 0.25 · qty >= min"}
        SKIP2(["HOLD / Blocked\nLogged to llm_strategy_run"])
        INTENT["Frozen OrderIntent\nLIMIT or MARKET contract boundary"]

        H --> O --> LG
        LG -- "Quiet chop / Cooldown" --> SKIP1
        LG -- "Triggered" --> TFM --> LLM
        O --> LLM
        LLM --> VAL --> HG
        HG -- "HOLD or Guard blocked" --> SKIP2
        HG -- "Allowed" --> INTENT
    end

    subgraph S2["2. Execution Flow · Adaptive 15s/5s Heartbeat"]
        RUN["ExecutionRunner\n1 owner/symbol · Safe pending replace · Gmail alert"]
        BRK["PaperBroker or Binance Cross Margin\nIdempotent clientOrderId · Optional USDT->FDUSD/USDC FX + 0.5% depeg breaker"]
        OCO["Exchange OCO Protection\nFail-closed SL/TP + emergency close fallback"]
        OS["One-Shot ExitPolicy v2\nAt +1.0R: close 70% -> SL to +0.15R -> runner TP >= 2.0R"]
        LED["ExecutionLedger\nAppend-only JSONL · Paper/Live isolated"]

        INTENT --> RUN --> BRK --> OCO --> OS --> LED
    end

    subgraph S3["3. Audit & Evolution Loop"]
        AUD["Actual Audits + LLM Counterfactual Audits\nLive/Paper fills & 15m One-Shot replay incl. Single Run"]
        UI["Local Dashboard · 8 Views\n/overview · /live · /tools · /decisions · /audits · /performance · /data · /logs"]
        EVO["4-Layer Evolution\nConfig/Gate -> Context -> Exit -> Blind A/B Models"]

        LED --> AUD
        SKIP2 -. "Counterfactual 15m replay" .-> AUD
        AUD --> UI --> EVO
        EVO -. "YAML single source of truth" .-> LG
    end

    classDef gate fill:#2a2210,stroke:#d4a348,color:#f5deb3,stroke-width:1.5px;
    classDef brain fill:#122436,stroke:#4ea1f3,color:#dceeff,stroke-width:1.5px;
    classDef exec fill:#102922,stroke:#4ecdc4,color:#d9f7f4,stroke-width:1.5px;
    classDef mute fill:#1a1f29,stroke:#5b677d,color:#b7c2d4,stroke-dasharray:4 3;

    class LG,HG gate;
    class TFM,LLM,INTENT brain;
    class RUN,BRK,OCO,OS,LED exec;
    class SKIP1,SKIP2 mute;
```

> **Clean contract boundary:** The Strategy Flow stops at a frozen `OrderIntent` (or `HOLD`). Execution—whether **Real Live**, **Paper Live**, offline backtest, or manual `/tools` OTOCO—consumes that contract independently on an adaptive `15s idle / 5s active` non-blocking heartbeat.

---

## Quick Start & Setup Guide

### Prerequisites
- **Python 3.12+** (tested on Python 3.12–3.14)
- **Node.js** *(optional, for development/testing)*: used by `./scripts/check.sh` (`node --check`) and JS unit tests
- **LLM API key**: `GEMINI_API_KEY` (default) or `DEEPSEEK_API_KEY`
- **Local TimesFM 3.0** *(optional but recommended)*: macOS Apple Silicon (MLX backend) + ~1.5 GB disk space
- **Binance Cross Margin API keys** *(optional)*: only needed for **Real Live**; **Paper Live** works out of the box without exchange keys

### 1. Clone & Install Core Dependencies

```bash
git clone https://github.com/jiangyang5157/binary-star.git
cd binary-star

python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
```

### 2. Configure Environment (`.env`)

```bash
cp .env.example .env
```

Edit `.env` and fill in what you need:

| Variable | Required for | Notes |
|---|---|---|
| `GEMINI_API_KEY` | Default LLM strategy (`gemini`) | Primary provider in `config/llm_strategy.yaml` |
| `DEEPSEEK_API_KEY` | Optional DeepSeek preset / auto-fallback | Enables stateless per-call failover from Gemini on 5xx/429 (`fallback:` in `config/llm_strategy.yaml`) |
| `BINANCE_API_KEY` / `BINANCE_API_SECRET` | **Real Live** & manual margin CLI only | Leave blank to use **Paper Live** safely |
| `FORECAST_PYTHON` | Custom TimesFM interpreter path | Defaults to `.venv-forecast/bin/python` |
| `DASHBOARD_TOKEN` | Optional HTTP Basic Auth | When set, requires HTTP Basic Auth on all Dashboard routes/APIs (any username, password = token); leave unset for passwordless local-only use |
| `SMTP_*` | Optional mobile Gmail alerts & daily digest | Full HTML trade lifecycle (`ENTER → FILLED → ONE-SHOT +1R → CLOSED`) + Daily Health Digest |

### 3. Install TimesFM 3.0 Dependencies & Local Weights

TimesFM runs inside an **isolated virtualenv** (`.venv-forecast/`) so MLX/HuggingFace packages stay decoupled from the core trading runtime, and loads a **SHA-256 pinned checkpoint** from `.models/timesfm-3.0-pytorch-297aa8f8/` (~1.2 GB, gitignored).

#### Option A — One-Command Setup Script (Recommended)

```bash
./scripts/setup_timesfm.sh
```

This script reads the pinned repo, revision, target directory, and SHA-256 directly from `config/forecast_models/timesfm3_mlx_research.yaml`, creates `.venv-forecast/`, installs `timesfm[mlx]==3.0.2` + `huggingface_hub`, downloads `config.json` & `model.safetensors`, and verifies the SHA-256 checksum.

To verify an existing setup without modifying anything:

```bash
./scripts/setup_timesfm.sh --check
```

#### Option B — Manual Installation

```bash
# 1. Create isolated forecast virtualenv & install TimesFM MLX
python3 -m venv .venv-forecast
.venv-forecast/bin/pip install -e '.[forecast-mlx]' huggingface_hub

# 2. Download pinned weights (~1.2 GB) into the exact configured checkpoint_dir
.venv-forecast/bin/python -c '
from huggingface_hub import snapshot_download
snapshot_download(
    repo_id="google/timesfm-3.0-pytorch",
    revision="297aa8f81ab7e152fa70c00de64e2da596d50572",
    local_dir=".models/timesfm-3.0-pytorch-297aa8f8",
    allow_patterns=["config.json", "model.safetensors"],
)
'
```

**Where everything is saved:**
- Isolated runtime: `.venv-forecast/` (auto-detected by `src/pipeline/forecast/warm_worker.py`; override via `FORECAST_PYTHON` in `.env`)
- Model weights: `.models/timesfm-3.0-pytorch-297aa8f8/` (`config.json` + `model.safetensors`)
- Generated forecasts: `data/live_15m_1h/forecast/timesfm3_mlx_research/`

> **No Apple Silicon or want to run offline A/B without TimesFM?** Offline evaluation supports `--no-forecast` (`scripts/eval_llm_strategy.py`); live loops expect local TimesFM weights (`.models/timesfm-3.0-pytorch-297aa8f8/`) and fail closed with a structured `forecast_error` skip if missing.

### 4. Validate Configs & Run Quality Gate

```bash
./scripts/check.sh                   # pyflakes + full src/ mypy + JS syntax + config_validate.py + 528 tests (incl. 8-page Chrome CDP smoke)
```

### 5. Launch Dashboard & Start Paper Live

```bash
./scripts/run_dashboard.sh
```

> On macOS, `run_dashboard.sh` wraps the server with `caffeinate` so idle sleep won't interrupt live loops (`--no-caffeinate` to disable). The server binds strictly to `127.0.0.1:8123` and **never auto-starts live loops**.

1. Open **`http://127.0.0.1:8123/live`**
2. Select **`Paper Live`** at the top
3. Enable the symbols you want, set per-symbol **Cap (USDT)** and **Risk %** (e.g., `1000` / `1.0%`), click **`Save`**, and click **`Start Paper`** (or **`Start All`**)
4. Explore **`/tools`** to run an immediate single-bar LLM analysis, **`/decisions`** to read the model's reasoning, and **`/performance`** / **`/audits`** to track outcomes.

When you are ready for real capital, add Binance Cross Margin keys to `.env`, switch `/live` to **`Live`**, and confirm **`Start Live`** per symbol or via **`Start All`**.

#### Running a Second Timeframe Profile (`1h_4h` Swing Standby)
Each timeframe profile runs cleanly as an isolated Dashboard process with its own `--timeframe`, `--data-root`, and `--port` (browser tabs and sidebar badges automatically display `[15m/1h]` vs `[1h/4h]`). Same-profile duplicates are blocked, while different profiles (`15m_1h` + `1h_4h`) coordinate safely on the same Binance account/symbol via cross-process dynamic trade leases & 4h priority barriers (`src/execution/symbol_lease.py`); optionally set `PEER_DASHBOARD_URLS` to show clickable sibling Workspace badges in the sidebar:

```bash
# Secondary 1h/4h swing dashboard (isolated root + port; safe for Paper Live or Form A dynamic-lease Real Live)
PEER_DASHBOARD_URLS="15m_1h=http://127.0.0.1:8123" \
  python3 -m src.dashboard.server --timeframe 1h_4h --data-root data/live_1h_4h --port 8124 --no-reload
```

---

## Everyday Operations & Customization

```bash
# Run LLM counterfactual audit across persisted Live + Single Run decisions
python3 -m src.stages.llm_outcome_audit ALL

# Run v2 Evolution diagnostics + 0-LLM A/B proposals (read-only) & human-gated YAML apply
python3 scripts/evolution_run.py
python3 scripts/evolution_apply.py --list latest

# Safe disk GC for old observation & orphan forecast JSON caches (dry-run by default)
python3 scripts/data_gc.py --keep-days 180
python3 scripts/data_gc.py --keep-days 180 --execute   # actually reclaim space

# Automated ops: Daily Health Digest email + macOS launchd scheduler (08:30 daily digest + Sun 04:00 180d GC)
python3 scripts/ops_daily_digest.py --preview --send-email
python3 scripts/ops_schedule.py install                # install | status | uninstall

# Manual Binance Cross Margin CLI (dry-run by default; add --execute to place orders)
python3 scripts/manual_margin_order.py status --symbol BTCUSDT
```

- **Add a new trading symbol (1 file)**: Add one entry under `symbols:` in [`config/instruments.yaml`](config/instruments.yaml) — its 4 dynamic TimesFM 1h forecast specs, Dashboard `/live` card, and `/data` specs appear automatically.
- **Route execution to `FDUSD` (0% Maker) or `USDC` (2 lines)**: On any symbol in [`config/instruments.yaml`](config/instruments.yaml), set `execution_symbol: BTCFDUSD` and `maker_fee_rate: 0.0` (optional; `BTCUSDT` currently executes directly on `USDT`). Market data & LLM analysis stay on `BTCUSDT` perpetuals; the broker handles live FX conversion and fail-closed `0.5%` depeg protection automatically.
- **Tune strategy / exit parameters (YAML single source of truth)**:
  - [`config/llm_strategy.yaml`](config/llm_strategy.yaml) — LLM model/provider/thinking, `decision_posture`, `fallback:` failover, `light_gate:` thresholds & macro-bar cooldowns, `hard_guard:` rails
  - [`config/execution.yaml`](config/execution.yaml) — `cancel_pending_on_tp_hit`, `heartbeat:`, `one_shot_exit:` trigger R, partial fraction, breakeven offset, and runner minimum TP
  - [`config/timeframes/<profile>/`](config/timeframes/) — Per-timeframe profile definitions and optional deep-merged overrides (`llm_strategy.yaml`, `execution.yaml`, `observation.yaml`)
  - [`config/prompts/llm_strategy_v3.md`](config/prompts/llm_strategy_v3.md) — Unified multi-timeframe system prompt (`Default to HOLD`)

---

## Further Documentation

| Document | Description |
|---|---|
| [`docs/README.md`](docs/README.md) | Full documentation index & precedence guide |
| [`docs/notes/current-workflows.md`](docs/notes/current-workflows.md) | End-to-end pipeline & artifact flow |
| [`docs/notes/design-multi-timeframe-architecture.md`](docs/notes/design-multi-timeframe-architecture.md) | Multi-timeframe (`15m_1h` / `1h_4h`) ADRs, empirical posture/exit laws & dual-process safety |
| [`docs/notes/live-operations.md`](docs/notes/live-operations.md) | Safe Live operation, recovery & overnight checklist |
| [`docs/notes/data-layout-2026-12-22.md`](docs/notes/data-layout-2026-12-22.md) | Canonical `data/live_15m_1h/` layout & GC guide |
| [`docs/notes/design-evolution-layer.md`](docs/notes/design-evolution-layer.md) | v2 Evolution Layer: MFE/MAE diagnostics, 0-LLM A/B proposals & rollback |
| [`docs/IMPLEMENTATION_PROGRESS.md`](docs/IMPLEMENTATION_PROGRESS.md) | Detailed module layout & verified baseline |
| [`TODO.md`](TODO.md) | Roadmap, 4-layer evolution principles & completed audit history |

> **Security & Risk Notice**: BinaryStar binds to `127.0.0.1` only—if you ever expose port `8123` beyond localhost (e.g. via reverse proxy/tunnel), set `DASHBOARD_TOKEN` in `.env` to enable built-in HTTP Basic Auth. Automated cryptocurrency margin trading carries significant financial risk; always verify with **Paper Live** and small `cap_usdt` first.

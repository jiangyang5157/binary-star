# Multi-Timeframe Architecture, Empirical Laws & Dual-Process Design

> Status: **Active (`v27.1.1`, 2027-01-01)** · Profiles: `15m_1h` (production live) & `1h_4h` (validated swing standby).
> Related configs: `config/{system,llm_strategy,execution}.yaml`, `config/prompts/llm_strategy_v3.md`, `config/timeframes/{15m_1h,1h_4h}/`.

---

## 1. Core Architectural Decisions (ADRs)

### ADR-1: Native `config/timeframes/<profile>/` Deep-Merge Inheritance (No `STRATEGY_BUNDLE`)
- **Rejected**: Creating a parallel `config/experiments/<name>/` tree, introducing a `STRATEGY_BUNDLE` abstraction, or forking a separate `prompt_swing.md` with hardcoded trading style rules. That breaks BinaryStar's Pure-LLM principle and duplicates prompt maintenance.
- **Adopted**: Every timeframe profile lives strictly under `config/timeframes/<profile>/` and optionally overrides global defaults (`config/{observation,llm_strategy,execution}.yaml`) via `src/utils/config_utils.py:deep_merge()`.
  - `15m_1h` inherits 100% of global defaults (zero override files beyond `profile.yaml` & `distill.yaml`).
  - `1h_4h` overrides only two minimal files:
    - `config/timeframes/1h_4h/llm_strategy.yaml` — **1 line**: `decision_posture: strict`
    - `config/timeframes/1h_4h/execution.yaml` — `heartbeat: 30s/10s` and `one_shot_exit: 50%@1.5R + BE +0.15R`

### ADR-2: One Unified Prompt (`llm_strategy_v3.md`) Driven by `decision_posture`
- All timeframes share **one** parameterized template (`config/prompts/llm_strategy_v3.md`, 19 placeholders rendered by `runner.py:render_prompt_text()`).
- Timeframe-dependent scales (micro/macro/HTF names, LIMIT validity `1..24h` vs `4..96h`, typical validity `4–12× macro`, TimesFM `range_72h` vs `range_96h`, One-Shot milestone text, and `decision_posture` clause) are injected deterministically from active profile & config—zero hardcoded `15m` / `1h` / `72h` / `+1.0R` prose inside the template.

### ADR-3: Dual-Process Physical Isolation (Port / Subdomain) Instead of In-Dashboard Profile Switching
- **Adopted**: Run each active timeframe as its own Dashboard server process with independent `--timeframe`, `--data-root`, and `--port`:
  - `15m_1h` → `data/live_15m_1h` on `:8123` (or reverse-proxy subdomain `15m-1h.<domain>`)
  - `1h_4h` → `data/live_1h_4h` on `:8124` (or reverse-proxy subdomain `1h-4h.<domain>`)
- **Why**:
  1. Complete physical isolation of `history/`, `observation/`, `forecast/`, `llm_strategy_run/`, `execution/`, `live.lock`, `forecast.lock`, `live_presets.json`, `logs/`, and browser origin storage (`localStorage` / `sessionStorage` / CSRF).
  2. Zero multi-timeframe dropdown complexity across all 8 Dashboard views; each process displays a read-only timeframe badge (`[15m/1h]` / `[1h/4h]`) in `<title>` and the sidebar header.
- **Safety boundary (Cross Margin invariant & Form A Dynamic Lease)**:
  - On one Binance Cross Margin account, positions and balances are net per symbol. Two processes running the *same* profile on the same symbol are hard-blocked at `start_live()`, while *different* profiles (`15m_1h` + `1h_4h`) coordinate via `src/execution/symbol_lease.py` under `data/.account_locks/`:
    1. **Peer presence lock (`peer_<acct>_<SYM>_<profile>.lock`)**: OS `flock` per `(account, symbol, profile)`; auto-releases on crash.
    2. **Dynamic active-trade lease (`lease_<acct>_<SYM>.lock` + `last_claim_<acct>_<SYM>.json`)**: acquired only while submitting/holding a pending order or open position, released automatically once flat; sibling processes skip broker/cycle activity while held (`other_profile_active`, 0 LLM tokens). If a lease owner crashes via `kill -9` while holding a trade, `last_claim` forces sibling processes Fail-Closed (`unclean_peer_exit`) until the owner recovers or the exchange is verified completely flat.
    3. **Higher-timeframe priority barrier (`barrier_<acct>_<SYM>_<cutoff_ms>.json`)**: at shared 4h closes, `15m_1h` waits up to 90s inside `async_cycle` for live `1h_4h` to publish `claimed` or `passed` (fail-open on peer death/timeout; 0ms overhead when running single-process).
    4. **Optional Workspace link**: set `PEER_DASHBOARD_URLS="1h_4h=http://127.0.0.1:8124"` to show a clickable sibling Workspace pill next to the read-only timeframe badge (hidden when unset).

---

## 2. Empirical Research Findings (Gemini Flash Lite + TimesFM 3.0)

### 2.1 `decision_posture` × Bar Smoothness Law
Under the exact same model (`gemini-flash-lite-latest`), `payload_profile: compact_b`, and unified `llm_strategy_v3.md`:

| Profile | Micro / Macro | `balanced` Posture | `strict` Posture | Locked Choice |
| :--- | :--- | :--- | :--- | :--- |
| **`15m_1h`** | `15m / 1h` (noisy micro) | `~50.8% HOLD` · `+2.51R OS / +4.87R Pure` | `94.6% HOLD` paralysis (`BTC 25/25 HOLD`) | **`balanced`** |
| **`1h_4h`** | `1h / 4h` (smooth swing) | `38% HOLD` overtrading (`BTC -7.09R`) | `82–88% HOLD` · **`+3.60R SEQ`** (both BTC & XAUT positive) | **`strict`** |

**Takeaway**: Noisier intraday bars naturally filter weak setups, so `strict` wording paralyzes the LLM; smoother 4h bars look "clean" far more often, so `balanced` wording causes overtrading and requires `strict` selectivity.

### 2.2 Exit Policy Scaling Across Timeframes (143-Day, 400-Cutoff Validation)
- **`15m_1h`** (`config/execution.yaml`): **`70% @ +1.0R + BE +0.15R + runner TP >= 2.0R`** — protects intraday gains against frequent mean-reversion/wick reversals (ranked #1 across 60d `exit_study_v2`, 80-pt DeepSeek, and live replay).
- **`1h_4h`** (`config/timeframes/1h_4h/execution.yaml`): **`50% @ +1.5R + BE +0.15R + runner TP >= 2.0R`** — validated across 143 days / 400 real-LLM + TimesFM `range_96h` cutoffs (`228 BTC + 172 XAUT`):
  - `+1.0R` variants shook out multi-day 4h swings prematurely.
  - Raising trigger to `+1.5R` with `50%` partial turned **both** symbols positive: **`+3.81R CF / +3.60R SEQ`** (`BTC +2.09R SEQ, DD -2.98R`; `XAUT +1.51R SEQ`).

### 2.3 Prompt Payload Slimming (`compact_b` vs `compact_a` vs `full`)
- On 59 identical live snapshots (`BTC 25 + XAUT 20 + ZEC 14`, 295/295 `ok`), orthogonal high-SNR `compact_b` (deduped 2D bar rows + price-unit TimesFM `p10/p50/p90_span`) cut median prompt tokens by **-41.7%** (`22.1K → 12.9K`) and swept lossless `compact_a` **3–0** across all symbols (`+2.75R` vs `-1.73R` One-Shot; `+3.40R` vs `-5.46R` Pure TP/SL). Tightening `hard_guard.min_rr_net` (`0.85 → 1.15`) lifted `compact_b` further to **`+3.28R` (`PF 1.427`)**.

### 2.4 Why `1h_4h` Uses `macro_hours: 840` (35 Days) & `range_96h`
- **Observation window (`macro_hours: 840`)**: Longest macro indicator is `EMA 200` (`200 × 4h = 800h = 33.33d`). Rounding up to the smallest whole week (7d multiple for weekend/weekly symmetry) gives **5 weeks = 35 days = 840h = 210 × 4h bars** (vs `15m_1h`: 2 weeks = 14 days = 336h).
- **TimesFM forecast horizon**: `15m_1h` uses `24h / 72h` (`range_72h`, 3d); `1h_4h` scales the long horizon to `24h / 96h` (`range_96h`, 4d) via `view_targets_for_cfg(cfg)` while preserving the 1h TimesFM context base (`1024 + 96 = 1120 <= 1152` tail buffer).

---

## 3. Profile & Symbol Selection Playbook

| Scenario / Symbol Archetype | Preferred Profile | Rationale |
| :--- | :--- | :--- |
| **Sample accumulation / fast iteration** (10d → 20–30 live trades) | `15m_1h` | 4× faster feedback loop; short holds limit overnight/macro gap exposure |
| **High-volatility / high-beta coins** (e.g. `ZECUSDT`, `SOLUSDT`) | `15m_1h` | Wide intraday ATR easily covers fees; `70%@1.0R` banks volatile spikes before snap-backs |
| **Low-volatility macro / gold-pegged assets** (e.g. `XAUTUSDT`) | `1h_4h` *(or `15m_1h` during high-ATR regimes)* | Narrow intraday ranges inflate `fee_r` on 15m; 4h swings yield cleaner trends and negligible fee drag |
| **Deep-liquidity majors** (e.g. `BTCUSDT`, `ETHUSDT`) | Both (`15m_1h` active chop/trend; `1h_4h` choppy fakeout regimes) | `1h_4h` filters 80% of intraday stop-hunts; `15m_1h` maximizes capital turnover in healthy intraday trends |

---

## 4. Engineering Invariants & Pitfalls (From Code Review)

Keep these invariants intact whenever modifying timeframe, execution, or storage code:

1. **Close-aligned multi-micro decision grids**:
   - Whenever `decision_micro_bars > 1` (e.g. `1h_4h` has `grid_step = 4`), decision bar `open_time` must align on **bar close** (`aligned_close = (now_ms // grid_ms) * grid_ms; ts = aligned_close - micro_ms`, producing `03:00/07:00/...` -> `cutoff_ms = 04:00/08:00/...`), never floored on `open_time` (`00:00/04:00/...` would fail `cutoff_ms % macro_ms == 0` 100% of the time).
   - Both `src/execution/live_loop.py:latest_closed_grid_ts()` and `src/stages/common.py:grid_ts()` enforce this invariant.
   - Paper Live `_paper_tick()` must replay every closed **micro** bar (`(now // micro_ms - 1) * micro_ms`), not wait for the next 4h grid jump.
2. **Always plumb `profile_id` from explicit `cfg`**:
   - Config loaders (`load_llm_strategy_config`, `load_light_gate_config`, `load_hard_guard_config`, `load_heartbeat_config`, `load_exit_policy`, `load_one_shot_exit_config`) and `config_fingerprint()` must resolve `profile_id` from `cfg` (not solely `os.environ`) so explicit-`cfg` callers never silently mix `15m_1h` and `1h_4h` parameters.
3. **One-Shot vs `orig_tp` precedence**:
   - When `orig_tp` is at or closer than One-Shot `trigger_r` (possible on `1h_4h` where `min_rr_net = 1.15 < trigger_r = 1.5`), exchange OCO fills 100% at `orig_tp`. `PaperBroker.on_bar()` skips One-Shot in this case so paper and live stay identical.
4. **Ledger & replay isolation**:
   - Real Live writes `<DATA_ROOT>/<SYM>/execution`, Paper Live writes `<DATA_ROOT>/paper_live/`, and Paper Replay writes `<DATA_ROOT>/paper_replay/` (and `/api/paper/replay` returns `409` while any live/paper session for that symbol is active/unresolved).
5. **Async cycle notification ordering**:
   - `LiveLoop._apply_completed_async_cycle()` must not pre-write `self._last_decision`; let `tick()` update `_last_decision` and call `_notify_order_intent()` right after `_refresh_equity()` so Order Intent emails see fresh equity and are never silently skipped.
6. **Per-symbol `manifest.json` consistency**:
   - Renaming a timeframe profile must update both `ROOT_MANIFEST.json` and per-symbol `<DATA_ROOT>/<SYM>/manifest.json` so `manifest.verify_manifest()` stays green.

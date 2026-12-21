# Research harness — strategy → decisions → one-position simulation → quality report

**Status:** 2026-12-20. Research only; does not place orders or write production artifacts.
**Entry point:** `scripts/research_audit.py`.
**Core:** `src/pipeline/strategy_decision/research.py` + `outcome_audit.simulate_selected`.

## Why

Before this, research was split across `step4_strategy_audit.py` (no audit timeout), `eval_strategy_decision.py` (hard-coded current binding), `portfolio_outcome_audit` (per-decision, not one-position), `paper_replay` (execution core) and ad-hoc `/tmp` scripts. The new harness gives one reproducible path for strategy research and keeps the semantics explicit.

## What it does

```text
observations / data/live_fut_15m
→ strategy decisions (stateless evaluator from flat config, or stateful sequence function)
→ one-position/one-owner simulation
   market: next micro open; limit: touch within pending_timeout_min
   fee/slippage; fixed SL/TP; SL-first; gap stop
   explicit audit timeout (hours; 48h headline; 0 disables)
→ trades + stats (dev/val/full) + integrity checks + MD/JSON/CSV
```

**Not** a paper/live execution engine. It does not write ledger/actual audit; final candidates still go through `src/execution/paper_replay.py` and `execution_outcome_audit`; live stays behind Arm/Start.

## Usage

```bash
# stateless strategy (existing evaluator + flat research config)
python3 scripts/research_audit.py --symbol BTCUSDT \
  --config research/step4/base/strategy_decision.macro_pullback_btc_v1.yaml \
  --timeout-hours 48 --split all \
  --out /tmp/research-b0.md --json-out /tmp/research-b0.json --csv-out /tmp/research-b0.csv

# stateful VP research scenario (sequence function; not a live binding)
python3 scripts/research_audit.py --symbol BTCUSDT \
  --config research/step4/configs/vp_value_rejection.yaml \
  --sequence-strategy research/step4/strategies/vp_scenarios.py:vp_value_rejection \
  --timeout-hours 48 --split full --out /tmp/research-vp1.md

python3 scripts/research_audit.py --symbol BTCUSDT \
  --config research/step4/configs/vp_lvn_breakout.yaml \
  --sequence-strategy research/step4/strategies/vp_scenarios.py:vp_lvn_breakout \
  --timeout-hours 48 --split full --out /tmp/research-vp2.md
```

Options:

- `--root` default `data/live_fut_15m`; `--symbol` default `BTCUSDT`
- `--config` flat research config (same format as `research/step4/base/*.yaml`)
- `--sequence-strategy path.py:function` for stateful research strategies
- `--split all|dev|val|full`; dev `<2026-10-16`, val `>=2026-10-16`
- `--timeout-hours` default **48**; `0` disables audit timeout (explicit, not recommended for headline)
- `--from/--to` optional ISO/ms; filters **decisions** for the report (strategy state is generated on the full stream first)
- `--out`, `--json-out`, `--csv-out`

## Stateful strategy interface

The production `builder.decide(observation, ...)` is stateless. VP scenario 2 (breakout → acceptance → retest) needs cross-bar state; the research harness supports:

```python
def my_strategy(observations: list[dict], dec_cfg: dict, cost: dict, pending_timeout_min: int) -> list[dict]:
    # inspect observations in order; return enter decisions with:
    # {"ts": int, "branch": str, "decision": {"action":"enter","side":"long|short",
    #   "order_intent": {"order_type":"market|limit", "entry":..., "stop_loss":...,
    #                    "take_profit":..., "risk_pct":0.5, "pending_timeout_min":0,
    #                    "limit_price":... (limit only)}}}
```

- The function owns state and emits only ENTERs; HOLD bars are omitted.
- Sequence functions may accept an optional **5th `context` argument** (`root`, `symbol`, `cfg`, `profile`) for timeframe/profile-aware features; e.g. `main_vp.py` derives macro interval/VP bars from the active profile and recomputes configurable macro VP. Existing 4-arg functions still work.
- For **production/live**, a stateful strategy would need the same state visible to the live loop (or precomputed into observation); this is NOT solved by the research harness. `vp_scenarios.py`/`main_vp.py` are research-only and not registered in production `STRATEGY_IDS`/binding.
- `research/step4/strategies/vp_scenarios.py` contains the scenario-1/2 adapters used for regression; configs in `research/step4/configs/vp_value_rejection.yaml` and `vp_lvn_breakout.yaml`.

## Simulation semantics (single source)

Per decision (`outcome_audit.simulate_selected`):

- market: next 15m open
- limit: for `pending_timeout_min` bars, long fills if `low <= limit_price`, short if `high >= limit_price`; fill price = limit; unfilled → `pending_timeout` (no trade; busy until pending deadline)
- fee: 2 × `taker_fee_rate` × entry; current `config/execution.yaml` = **0.00075/side** (0.1% × BNB 25% discount; actual effective; research formula is simple round-trip at entry, not dual-notional); stop slippage buffer from instrument config
- fixed SL/TP; SL-first; gap stop; optional timeout exit at first open after `timeout_hours` deadline
- one-position: an ENTER at `ts <= busy_until_ts` is counted `busy`; new entries only after exit/pending expiration
- `enter == resolved + busy + pending_timeout/no_bar + open_end + bad_order`

## Regression evidence (2026-12-20)

- **B0 `macro_pullback_btc_v1`** (48h, one-position, fee 0.00075/side BNB-discounted): harness full n11 +14.668R avg +1.333 DD -2.43; dev n6 +7.249; val n5 +7.419 — matches the saved B0 report (old 0.1% numbers: +13.890R).
- **VP scenario 1** (`one_bar buf0.5 TP opposite`): harness full n570 -406.416R vs earlier temp n569 -405.181R (one extra late/edge trade; same direction/magnitude; no quality).
- **VP scenario 2** (`vol≥1.2, 2R, buf1.0`): harness full n273 -94.264R / dev n226 -83.460 / val n47 -10.804 — exact match.
- Tests: `tests/unit/test_research_audit.py` covers timeout conversion, one-position/busy, limit/timeout, integrity, split masks.

## Limitations / next

- `--from/--to` filters decisions **after** state generation; state at window start can carry from earlier bars. For rigorous window OOS, build decisions on the window (or reset state explicitly).
- No partial/trailing/add/time-stop; fixed SL/TP only (matching current live OCO; research timeout is an explicit audit horizon, not a live exit).
- Paper/live execution uses `PaperBroker`/`ExecutionRunner`; actual audit separate. Do not mix research trades with actual ledger.
- Stateful strategies are research-only; promoting one requires a live state story.
- Existing `step4_strategy_audit.py` remains for its detailed per-group/CSV/integrity reports and old research; new work should prefer `research_audit.py`.

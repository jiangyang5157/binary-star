> **SUPERSEDED / spot data deleted (2026-12-21):** spot roots `data_15m_eth`, `data_15m_eth_long` and `research/step8_eth/data` were deleted. Futures revalidation is in `research/step9_eth_fut/README.md`; it produced no Gate PASS long or short. Live `data_15m/ETHUSDT` spot data was retained only because the old spot ETH live session was still running.

# Step8 — ETHUSDT spot-margin long/short research (2026-12-21)

**Status: research only. No live binding, no release, no orders.**
BTC/XAUT live was not touched.

## Why this root is separate

Previous BTC/XAUT research used **USD‑M futures** klines (`BinanceFuturesClient` → `/fapi/v1/klines`), while live execution is **Spot Margin Cross**. For ETH we deliberately used **spot** history so research matches the execution venue:

- source: **Binance Vision spot** (`data/spot/...`, not `/fapi`), downloaded by `fetch_spot_history.py`
- 15m: **69,493** bars · 1h: **17,374** bars
- range: **2024-12-26 00:00 → 2026-12-19 21:00 UTC** (≈720d)
- gaps: **0**
- isolated root: `data_15m_eth/` (ignored; live root `data_15m` untouched)
- observations: **68,150** (`data_15m_eth/ETHUSDT/observation`)
- feature table: 68,150 × 180 (`research/step8_eth/data/eth_features.pkl`, ignored)

**Open P1:** `ensure_history()` in the live pipeline still fetches futures klines. If this ETH candidate is ever productionized, the live input pipeline must be switched to spot (or basis must be explicitly accepted/measured). Do not release without resolving that.

## Market diagnosis (720d spot)

- ETH return: **−55.8%** (strong bear regime)
- median 15m ATR: **0.414%** of price; fee 0.075%/side; borrow sensitivity 10% APR; stop slip $1.
- Result: a clear **short-trend** edge; **no durable long edge** was found in this sample.

## Retained research candidate — `eth_trend_short` (SHORT only)

Rules (decision at closed 15m bar, market next open):

```text
macro h_align == bearish_stack
AND micro RSI14 > 65
AND micro ATR percentile >= 60
→ SHORT market next open
SL = entry + 5 × micro ATR
TP = entry − 4R  (= −20 × micro ATR)
no position timeout (live semantics); 72h is audit only
risk_pct 0.5%; read_mode none; no LLM
```

### Hard Gate — PASS (selected variant)

`reports/eth_short_trend_PASS_rsi65.md` / `.json`; config `configs/eth_trend_short.yaml`; strategy `strategies/eth_trend_short.py`.

| metric | standard 72h | no-timeout |
|---|---:|---:|
| n | 71 | 45 |
| net R (after 10% APR interest) | **+25.623** | **+35.277** |
| avg R | +0.361 | +0.784 |
| win rate | 50.7% | 37.8% |
| PF | 1.81 | 2.26 |
| max DD | −8.48R | −8.44R |
| bootstrap p05 | +0.0529 | +0.2286 |
| quarter positive ratio | 0.625 (5/8) | 0.625 (5/8) |
| TP/SL price-band exceedance | 0 / 0 | 0 / 0 |
| timeout_n | 33 | 0 |

All 8 Gate criteria pass. **But see fragility below — this is a research candidate, not validated production and not live-approved.**

### Fragility / multiple-testing warning

- no-timeout **n=45** only; 37.8% win; low-win/high-R tail.
- `validate_candidate.py` split (lab, no interest, so slightly different net):
  - early (< 2026-09): n=38, net **+14.21R**, avg +0.374, bootstrap p05 **−0.157** (not statistically positive);
  - current (≥ 2026-09): n=7, net **+17.33R**, avg +2.476, win 71.4%;
  - validation (≥ 2026-11): n=6, net +13.45R;
  - **2026Q4 alone: n=7, +17.33R**; 2025Q2 −5.24R, 2025Q3 −2.15R, 2026Q3 −3.37R.
- RSI 60 version (`eth-short-s5.0-t4.0-atr60`) has more trades (n=71 std / 56 no-TO, no-timeout +28.38R, PF 1.76, DD −7.65R, 0 filter fails) but **fails only bootstrap: −0.021** → Gate REJECT.
- RSI 65 was chosen after seeing RSI 60 fail; 16 Gate trials and ~9,974 exploration configurations were run. Bootstrap p05 **does not correct selection/overfitting**. A local sensitivity grid (`data/candidate_sensitivity.csv`, 30 variants, lab no-interest) shows 23/30 with positive p05, so the region is not a single point — but it is still in-sample selection.

### Other short candidates

- Short mean reversion (`h_rsi>70, atr>=60, stop4, TP6, market`): Gate REJECT — standard n=204 net **−2.36R**, no-timeout n=109 +11.64R, bootstrap −0.28; not retained.
- Other short trend variants: all Gate REJECT on bootstrap; see `reports/gates/` and `research/experiments.jsonl` (16 ETH Gate entries).

## Long side — no quality asset found

Explored (exact ETH spot features): macro-bullish pullback, long breakout, RSI/CLV capitulation reversal, macro/micro VP/VAL reclaim, long mean reversion. Results in `data/explore_long_results.csv`, `data/explore_mr_results.csv`.

- Long trend/breakout is **early-period only**; current/validation mostly negative.
- Best overall long nets are concentrated in early data; no long variant is positive in both current and validation with n≥30.
- Long mean reversion is weak/negative overall (some late-only tiny positive with bad early).
- ETH's 720d −55.8% regime is hostile to long; we did **not** force a long candidate.

**Conclusion: ETH has a research PASS short-trend candidate; long remains no-edge in this sample. Do not add ETH to live.**

## Reproduction

```bash
# data (ignored): fetch spot 15m/1h via Binance Vision
python3 research/step8_eth/fetch_spot_history.py
# observations (took ~29 min; root data_15m_eth)
DATA_ROOT=data_15m_eth python3 -m src.stages.observation ETHUSDT --all --workers 4
python3 research/step8_eth/build_features.py
python3 research/step8_eth/explore_trend.py
python3 research/step8_eth/explore_mr.py
python3 research/step8_eth/explore_long.py
python3 research/step8_eth/validate_candidate.py
# Gate (selected; needs eth_exchange_info snapshot)
python3 scripts/experiment_gate.py --symbol ETHUSDT --root data_15m_eth \
  --config research/step8_eth/configs/eth_trend_short.yaml \
  --sequence-strategy research/step8_eth/strategies/eth_trend_short.py:eth_trend_short \
  --exchange-info research/diagnostics/2026-12-21/eth_exchange_info.json \
  --set rsi_min=65 --label eth-short-s5-t4-atr60-rsi65
```

## Files / audit

- `strategies/eth_trend_short.py` — short trend (Retained candidate)
- `strategies/eth_short_mr.py` — short MR (rejected; research only)
- `configs/eth_trend_short.yaml` (rsi_min 65), `configs/eth_short_mr.yaml`
- `reports/eth_short_trend_PASS_rsi65.{md,json}` — selected Gate PASS
- `reports/eth_short_trend_near_rsi60.{md,json}` — near-pass (bootstrap failed)
- `reports/gates/` — all 16 ETH Gate reports
- `research/experiments.jsonl` — 16 Gate experiments + ETH exploration batch; cumulative trials after batch **41,942**
- `research/diagnostics/2026-12-21/eth_exchange_info.json` — spot filters used by Gate

**No production evaluator, no `config/strategies` release, no `config/strategy_decision.yaml` binding, no live orders.** Next validation must be independent/forward data (or paper); do not tune further on this 720d sample and do not call it production-ready.


## Production release (2026-12-21) — ETH short only

- Release: `config/strategies/eth_trend_short_r1.yaml` → `eth_trend_short_r1`; strategy id `eth_trend_short`; production evaluator `src/pipeline/strategy_decision/eth_trend_short.py`.
- Binding: `config/strategy_decision.yaml` ETHUSDT, priority 10, `live_enabled: true`; instrument `config/instruments.yaml`.
- Data path: `config/system.yaml data.spot_symbols=["ETHUSDT"]`; `store.history.ensure_history` uses **Binance Spot public klines** for ETH and skips futures derived (no OI/funding/LS for ETH); ETH spot raw history installed at `data_15m/ETHUSDT/history`; live observation builds on demand.
- Parity: research 385 signals / production 385; 239 tests; config_validate 0/0.
- **Still fragile**: n=45 no-timeout; early bootstrap −0.157; Q4 2026 concentration; RSI60 fails; canary only. No ETH long.
- **Dashboard restart required**; user starts/stops dashboard; do not restart with BTC/XAUT position/pending.

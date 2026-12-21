# Step9 — ETHUSDT futures-data revalidation & long/short re-research

**Status: futures revalidation FAILED to produce a Gate PASS for ETH. No ETH futures release/binding.**
Spot research roots were deleted (`data/research/eth_spot_15m_720d`, `data/research/eth_spot_15m_2020_2026`, `research/step8_eth/data`). **Live root `data/live_fut_15m/ETHUSDT` spot data was NOT deleted** because the running ETH live session uses it; it must be stopped before deleting/replacing.

## Data

- source: **Binance Vision USD-M futures** `futures/um/monthly|daily/klines/ETHUSDT/15m|1h`
- 720d: 15m 69,493; 1h 17,374; 2024-12-26 → 2026-12-19; gaps 0
- funding: public `/fapi/v1/fundingRate`; 2,172 rows; written to `history/derived/funding_rate.jsonl`
- OI/LS/taker history: not available for 720d via REST/Vision at this time (only ~30d REST); not collected
- isolated root: `data/research/eth_fut_15m_720d`; observations 68,150; features 180 columns (`eth_fut_features.pkl`, ignored)
- Long-history futures: 2020-01-01 → 2026-12-19; 15m 244,309; 1h 61,078; root `data/research/eth_fut_15m_2020_2026`; features 244,308 (`eth_fut_long_features.pkl`, ignored)
- execution remains **Spot Margin**; Gate uses spot `eth_exchange_info` + 10% APR borrow + 0.075%/side + $1 slip. Futures research vs spot execution basis is accepted (current ~4bps).

## Revalidation of the existing spot release

`eth_trend_short_r1` (rsi65, atr60, stop5, TP4, market) on **futures** 720d:

| metric | 72h | no-timeout |
|---|---:|---:|
| n | 114 | 84 |
| net R (after int.) | +2.366 | +34.64 |
| PF | 1.045 | 1.489 |
| max DD | −16.09R | −14.56R |
| bootstrap p05 | **−0.3305** | **−0.1971** |
| quarter ratio | 0.50 | 0.625 |
| TP/SL fail | 0/0 | 0/0 |

**REJECT** (bootstrap, and standard net only marginally positive).  
→ The spot Gate PASS **does not transfer** to futures; do not silently switch the release.

## Futures short scans / Gate results

Full scans: `data/explore_trend_results.csv` (3,193), `data/explore_mr_results.csv` (2,304), `data/explore_long_results.csv` (2,664).

All tested Gate candidates **REJECT** (mostly only bootstrap fails):

| candidate | n no-TO | net no-TO | PF | DD | boot p05 | standard net | Gate |
|---|---:|---:|---:|---:|---:|---:|---|
| rsi65 atr60 s5 t4 (current spot recipe) | 84 | +34.64 | 1.49 | −14.56 | −0.197 | +2.37 | REJECT |
| rsi60 atr50 s2.5 t8 | 105 | +44.00 | 1.50 | −16.77 | −0.137 | +20.07 | REJECT |
| rsi60 atr60 s5 t4 | 53 | +20.64 | 1.58 | −7.61 | **−0.0808** | +20.13 | REJECT |
| rsi60 atr40 s2.5 t8 | 114 | +24.09 | 1.26 | −20.25 | −0.253 | +12.15 | REJECT |
| rsi60 atr60 s3.5 t8 | 55 | +8.62 | 1.23 | −17.14 | −0.481 | +13.16 | REJECT (tp fail 1) |
| below55/200, no RSI, atr20 s3.5 t6 | 85 | +42.10 | 1.65 | −15.77 | −0.022 | −6.82 | REJECT |
| below55/200, rsi50 atr40 s4 t4 | 91 | +27.34 | 1.43 | −11.71 | −0.073 | −5.63 | REJECT |
| dnflag below55, rsi50 atr40 s4 t4 | 123 | +35.83 | 1.42 | −18.89 | **−0.0318** | +3.80 | REJECT |
| short MR h_rsi70 atr60 s4 t6 | 106 | +13.75 | 1.20 | −19.63 | −0.262 | −7.99 | REJECT |

No futures short candidate passes Gate (several are close on no-timeout but fail bootstrap; some have negative standard 72h). **Do not release a futures short.**

## Long revalidation

- 720d futures `explore_long.py` (2,664 configs): bullish macro/breakout/MR all positive **early only**; current/validation mostly negative or no trades. Example best `LONG bull_stack above55 atr>=60 s3.0 t6` n=105 +27.80R, early +34.32, current −6.51, validation −1.06 — not current-valid.
- 2020–2026 futures long scans (`explore_long_regime.py` 384; `explore_long_tight.py` 256): full/train positive but recent 2025–2026 weak/negative; `PB` large TP candidates not price-band-safe; no durable current long.
- **No ETH long candidate**; no Gate run can fix a regime/current-edge failure.

## Conclusion / live decision

- **Futures data does not validate the previous spot short, and produces no Gate PASS long or short.**
- **Current live ETH is still the old spot-based `eth_trend_short_r1`, running**; it is fragile and futures-failed. I did **not** stop it (user manages dashboard) and did **not** delete its live data.
- Recommended: **stop ETH live now**; then we can delete `data/live_fut_15m/ETHUSDT` spot live data and decide whether to keep ETH out of live until a futures-validated candidate exists (or accept the old spot canary separately).
- BTC/XAUT live untouched; they do not use ETH data.
- Next if continuing: use funding/OI/LS more carefully; but OI/LS 720d history is not available in this archive path; funding was fetched. A proper futures long/positioning study needs longer derivatives history.

## Artifacts

- `revalidate_short_rsi65.{md,json}`
- `eth-fut-short-*`, `eth-fut-v2-*`, `eth-fut-short-mr-*` Gate reports
- `explore_trend.py`, `explore_mr.py`, `explore_long.py`, `explore_long_regime.py`, `explore_long_tight.py`
- `strategies/eth_short_v2.py`, `configs/eth_short_v2.yaml`
- `research/experiments.jsonl`: futures Gate entries + 8,801-scan batch; cumulative **51,394**

**No ETH futures release; no ETH live switch; no live orders were placed by this research.**

## UPDATE — futures funding-crowding short PASS (research only)

After the price-only revalidation failed, funding history was used (2,172 funding events; funding only; OI/LS long history unavailable). A **new futures short candidate** was found and passes Gate.

### Rule — `eth_funding_short` (research)

```text
macro h_align == bearish_stack
AND funding_rate percentile over last 90 funding events > 85
AND micro ATR percentile >= 60
AND TP price-band feasibility: target_r * atr_stop * micro_ATR / close <= 20%
→ SHORT market next open
SL = 2.5 × micro ATR
TP = 8R
no position timeout; 72h audit only
```

Funding uses the latest funding event `positioning.funding_rate.last` / `last_ts`; rolling 90 distinct funding events (30d at 8h cadence); percentile = share of last 90 events ≤ current event.

### Gate — PASS (`eth-fut-fund-short-pct90-thr85-atr60-s2.5-t8-max20`)

| metric | standard 72h | no-timeout |
|---|---:|---:|
| n | 43 | 33 |
| net R after interest | **+32.289** | **+56.277** |
| avg R | +0.751 | +1.705 |
| win rate | 34.88% | 33.33% |
| PF | 2.085 | 3.306 |
| max DD | −6.15R | −8.39R |
| bootstrap p05 | **+0.0174** | **+0.5913** |
| quarter ratio | 0.571 | 0.714 |
| TP/SL fail | 0/0 | 0/0 |

All 8 Gate criteria PASS.
The first run without the causal `max_tp_pct=20` feasibility filter failed only because one 2025-10-10 trade had a TP 75% below entry (outside Binance 20% PERCENT_PRICE_BY_SIDE); filtering impossible TPs is a causal exchange-feasibility rule, not fitted to returns.

`z90` variant (`funding z-score >1`, same ATR/stop/TP/max20) also Passes Gate (no-TO n44 +52.73R, boot +0.217) but its standard bootstrap is −0.018 and is weaker; `pct90` is selected.

### Fragility (must read)

- no-timeout **n=33**, standard n=43; low frequency.
- 2026Q4 alone 8 trades **+34.38R**; earlier quarters mixed: 2025Q2 +14.01, 2025Q3 −2.18, 2025Q4 +4.59, 2026Q1 +7.64, 2026Q2 +6.08, 2026Q3 −6.26.
- standard bootstrap +0.0174 is razor-thin; no-timeout n33; no independent OOS.
- We tried 2,523 funding scan configs; one PASS is selected after many tests; **not production-ready**.
- Funding signal from **futures**; execution remains **Spot Margin**; basis ~4bps accepted; borrow 10% APR in Gate.
- **No long candidate**; funding long candidates are early-only/current negative.

### Live status

- **Not released, not bound, no production evaluator for `eth_funding_short` yet.**
- Current running ETH live is still the old **spot** `eth_trend_short_r1` (fails futures revalidation). I did not stop it and did not delete live spot `data/live_fut_15m/ETHUSDT`.
- To use the futures funding short live, user must **Stop ETH / restart dashboard**; then we need to:
  1. delete/replace `data/live_fut_15m/ETHUSDT` spot data with futures raw.
  2. remove ETH from `spot_symbols`.
  3. install futures funding derived in live root (or let ensure_history fetch recent 29d).
  4. productionize `eth_funding_short`, tests/parity, release; rebuild live observations; then start.
- **No ETH long**.

Artifacts: `eth-fut-fund-short-pct90-thr85-atr60-s2.5-t8-max20.{md,json}`, `eth-fut-fund-short-z90-thr1-atr60-s2.5-t8-max20.{md,json}`, `fund_short_audit.{md,json}`, `strategies/eth_funding_short.py`, `configs/eth_funding_short.yaml`, `explore_funding_results.csv`.

## Long-history funding-short validation (2020–2026 futures, raw features)

`validate_funding_long.py` replays the same `eth_funding_short` rule on 2020-01→2026-12 futures (funding history 7,635 events; 244k 15m bars):
`bearish_stack + funding 90-event percentile>85 + ATR percentile>=60 + TP-band<=20% + stop2.5ATR + TP8R + no timeout`.

| split | n | net R | avg R | PF | max DD | bootstrap p05 |
|---|---:|---:|---:|---:|---:|---:|
| full 2020–2026 | 74 | **+79.04** | +1.068 | 2.25 | −11.10 | **+0.364** |
| train 2020–2023 | 34 | +20.21 | +0.594 | 1.65 | −8.67 | **−0.396** |
| OOS 2024–2026 | 40 | +58.83 | +1.471 | 2.83 | −8.54 | **+0.383** |
| recent 2025–2026 | 36 | **+63.23** | +1.756 | 3.28 | −8.54 | — |

By year: 2022 +17.93, 2023 +2.28, **2024 −4.40**, 2025 +14.09, **2026 +49.15**; 2026Q4 +33.20, 2026Q3 −8.54.

**Interpretation:** the funding-crowding short has positive full/OOS/recent evidence in futures, but:
- train 2020–2023 is weak and bootstrap negative;
- 2024 is negative;
- 2026 (especially Q4) dominates;
- 74 trades over 7 years; no independent untouched OOS;
- therefore still **fragile research candidate**, not production.
- no ETH long candidate in futures either.

**Productionization caveat:** `eth_funding_short` needs a rolling 90-funding-event percentile. The existing production `decide()` is stateless and a single observation only carries `funding_rate.percentile_168h` (7d), not 30d/90-event percentile. To release it live, we need either a stateful funding evaluator or add the 90-event percentile to observation; the current research strategy cannot be dropped into the stateless evaluator unchanged. No production evaluator/release/binding exists for it yet.

**Live:** still old spot `eth_trend_short_r1` running; no switch; user must stop ETH/dashboard before data path switch.


## 2026-12-22 — field-based production release (after user stop)

User stopped ETH/dashboard. Data path switched:

- deleted live spot `data/live_fut_15m/ETHUSDT` (old spot) and replaced it with **USD-M futures** raw + funding derived; `config/system.yaml spot_symbols: []`.
- added additive observation fields `positioning.funding_rate.percentile_90e` / `z_90e` (backfilled 68,150 research observations; live observations build with them).
- production evaluator `src/pipeline/strategy_decision/eth_funding_short.py`; release `config/strategies/eth_funding_short_r1.yaml`; binding `ETHUSDT -> eth_funding_short_r1` priority10, live_enabled true; old spot `eth_trend_short_r1` unbound.
- **Field-based Gate PASS** (uses observation `percentile_90e`; matches production exactly): std n39 +31.975R PF2.17 DD−9.68; no-TO n31 +50.775R PF3.20 DD−4.62; boot p05 +0.0309/+0.5057; 0 TP/SL; quarter noTO 0.714. Report `eth-fut-fund-field-pct90-thr85-atr60-s2.5-t8-max20.{md,json}`.
- Production parity: **555/555** signals; 239 tests; config_validate 0/0.
- **No long**; still fragile (n31 no-timeout; standard quarter 0.429; 2026-concentrated; funding-only derivatives).
- Dashboard remains **stopped**; user must restart, Arm, Start ETH. No orders placed by research.


Historical audit artifacts (`fund_short_audit.json/.md`, etc.) contain the old `data_15m_eth_fut` data_root string as provenance; active paths are now `data/research/eth_fut_15m_720d`. See `docs/notes/data-layout-2026-12-22.md`.

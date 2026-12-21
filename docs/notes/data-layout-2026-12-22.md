# Data layout & path mapping (2026-12-22)

All local data roots live under `data/` with uniform naming:

```text
<scope>_<asset?>_<venue>_<tf>_<range>
```

| new path | old path | contents |
|---|---|---|
| `data/live_fut_15m/` | `data_15m/` | canonical live root: BTCUSDT / ETHUSDT / XAUTUSDT, all USD-M futures data, Spot Margin execution, logs |
| `data/research/btc_fut_15m_720d/` | `data_15m_720d/` | BTC futures 720d research root |
| `data/research/eth_fut_15m_720d/` | `data_15m_eth_fut/` | ETH futures 720d research root |
| `data/research/eth_fut_15m_2020_2026/` | `data_15m_eth_fut_long/` | ETH futures long-history research root |

Deleted (not renamed): `data_15m_eth/` (spot ETH 720d), `data_15m_720d` spot counterparts, `data_15m_eth_long/` (spot ETH long), `research/step8_eth/data/`. These were spot ETH research data removed on user request.

## Reference audit (2026-12-22)

Synced to new paths:

- live config: `config/system.yaml data.root`; `data.spot_symbols=[]`
- live code: `src/execution`, `src/dashboard`, `src/pipeline` use `data_root()` from config (no hardcoded old roots)
- production scripts: `scripts/*` defaults (`research_audit.py`, `experiment_gate.py`, `run_trend_paper_replay.py`, step4 scripts, etc.)
- tests: `tests/unit/test_pipeline_data.py` expects `data/live_fut_15m`
- active research scripts: `research/step5/6/7_xaut/8_eth/9_eth_fut/*.py`
- active docs: `README.md`, `config/timeframes/README.md`, `docs/notes/live-operations.md`, `docs/notes/research-harness.md`, `docs/notes/decision-grid.md`, `TODO.md`, `research/step9_eth_fut/README.md`
- `.gitignore`: ignores `data/` (and legacy `data_*/`)

**Intentionally historical (not rewritten):** generated research reports/audits/JSON and old notes under `research/step4/reports/`, `research/step5/`, `research/step6/`, `research/step7_xaut/`, `research/step8_eth/`, `research/step9_eth_fut/*_audit*`, `research/experiments.jsonl` still contain old path strings as provenance of when they were generated. Runtime code never reads those report paths. If you want historical reports mass-rewritten to new names, that is a separate docs-only cleanup; mapping is in this file.


## Broken symlinks found and fixed (2026-12-22)

After moving `data_15m` → `data/live_fut_15m`, the 720d BTC research root had two old relative symlinks (`data/research/btc_fut_15m_720d/{BTCUSDT,XAUTUSDT}/history -> ../../data_15m/...`) that became broken. Fixed to `../../../live_fut_15m/{BTCUSDT,XAUTUSDT}/history`; both resolve. No other symlinks were found under `data/`. This was a real missed reference in the rename audit.

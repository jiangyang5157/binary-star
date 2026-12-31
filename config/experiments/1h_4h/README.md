# Isolated `1h_4h` Swing Research Sandbox (`BTCUSDT` + `XAUTUSDT`)

Runs completely isolated from live `15m_1h_m15` (`data/live_fut_15m/`, port `8123`):

```bash
export TIMEFRAME_PROFILE=1h_4h
export DATA_ROOT=data/research_1h_4h
export LLM_STRATEGY_CONFIG=config/experiments/1h_4h/llm_strategy.yaml
export EXECUTION_CONFIG=config/experiments/1h_4h/execution.yaml
```

- **Timeframe triad**: `1h` micro / `4h` macro / `1d` HTF (`6×4h`)
- **TimesFM targets**: `range_24h`, `volatility_24h`, `range_96h`, `volatility_96h`
- **LIMIT validity**: `4..96h` (`1..24 × 4h`)
- **Cooldown**: `8h` (`2 × 4h`)
- **Parallel Paper Live Dashboard (optional)**:
  `python3 -m src.dashboard.server --host 0.0.0.0 --port 8124 --no-reload`

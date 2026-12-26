# Forecast Input Specs

Production 1h TimesFM targets (`log_range24`, `log_range72`, `log_rv24`, `log_rv72`,
`context_bars=1024`) are **synthesized dynamically** in
`src/pipeline/forecast/contract.py` for every instrument registered in
`config/instruments.yaml`.

- **Adding a new symbol**: add it to `config/instruments.yaml` only — no forecast YAML copy-paste required.
- **Custom overrides**: placing `<spec_id>.yaml` directly in this directory overrides the dynamic template for that spec ID.
- **Historical ablation specs**: the 48 historical BTC/XAUT TimesFM evaluation ablation specs live alongside their reports in `research/forecast_eval/specs/` to keep `config/` strictly active-only.

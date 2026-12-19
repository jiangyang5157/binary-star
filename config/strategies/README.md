# config/strategies

## 当前 Step4 releases（主线）

- `ema_adx_band_btc_v1.yaml` — BTC `ema_adx_band`，both，fixed SL/TP，read none。
- `ema_macro_trend_xaut_v1.yaml` — XAUT `ema_trend` (macro signal short-only + risk filters)，read none。
- 这些文件被 `config/strategy_decision.yaml` 的 `symbols.<SYM>.strategies[].release` 引用；`strategy_decision` / `portfolio_decision` 只读它们。

## Legacy（旧 dashboard/live 链，暂留）

- `vp_trend/`、`vp_range/` — 旧 `src/strategies` 的 config/schema + `vp_trend/overrides/XAUTUSDT.yaml`；由旧 `LiveRunner`/dashboard（`stages.run`/`decision.py`）使用。
- **Step4 主线不使用它们**；等 Step4 接 order management/live、旧 dashboard 迁移后一并退役（`TODO.md`）。
- 旧的 A′ overrides（`config/strategies/<name>/overrides/<SYM>.yaml`）仅 legacy；Step4 的 override 机制是 release params + symbol binding + research YAML。


## Cleanup 2026-12-19

- old `vp_range` / `vp_trend` strategy configs removed (legacy LLM chain; 0-LLM active releases are `ema_*`).

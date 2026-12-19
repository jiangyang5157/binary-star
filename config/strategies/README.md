# config/strategies

## 当前 Step4 releases（主线）

- `ema_adx_band_btc_v1.yaml` — BTC `ema_adx_band`，both，fixed SL/TP，read none。
- `ema_macro_trend_xaut_v1.yaml` — XAUT `ema_trend` (macro signal short-only + risk filters)，read none。
- 这些文件被 `config/strategy_decision.yaml` 的 `symbols.<SYM>.strategies[].release` 引用；`strategy_decision` / `portfolio_decision` 只读它们。
- Step4 的 override 机制 = release params + symbol binding + research YAML；旧 A′ `overrides/<SYM>.yaml` 已清理。

## Cleanup 2026-12-19

- old `vp_trend` / `vp_range` strategy configs + `vp_trend/overrides/XAUTUSDT.yaml` removed（legacy LLM chain；0-LLM active releases are `ema_*`）。
- 旧 `src/strategies/vp_*` 与旧 `LiveRunner`/dashboard 已删除；本目录只剩上面两个当前 release。

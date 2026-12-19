# config/strategies

## 当前 Step4 releases（主线）

- `ema_adx_band_btc_v1.yaml` — BTC `ema_adx_band`，both，fixed SL/TP，read none。
- `ema_macro_trend_xaut_v1.yaml` — XAUT `ema_trend` (macro signal short-only + risk filters)，read none。
- `macro_pullback_btc_v1.yaml` — BTC 15m research candidate（macro 1h stack + 15m pullback；**未绑定 live**），read none。

所有 release 顶层声明 `order_types` / `default_order_type`；当前 releases 都是 `[market]` / `market`。策略每次 `order_intent` 决定 type；`limit` 需要 `limit_price` 与 `pending_timeout_min`。执行层只按 intent 路由，不自动按距离选 market/limit。
- 这些文件被 `config/strategy_decision.yaml` 的 `symbols.<SYM>.strategies[].release` 引用；`strategy_decision` / `portfolio_decision` 只读它们。
- Step4 的 override 机制 = release params + symbol binding + research YAML；旧 A′ `overrides/<SYM>.yaml` 已清理。

## Cleanup 2026-12-19

- old `vp_trend` / `vp_range` strategy configs + `vp_trend/overrides/XAUTUSDT.yaml` removed（legacy LLM chain；0-LLM active releases are `ema_*`）。
- 旧 `src/strategies/vp_*` 与旧 `LiveRunner`/dashboard 已删除；本目录当前有上述 3 个 release（其中 `macro_pullback_btc_v1` 未绑定 live）。
- 所有 release 顶层声明 `order_types` + `default_order_type`；当前均为 `[market]` / `market`。`vp_regime` 仅历史参考，不复用/不绑定。

# Feature v2 构建/覆盖统计（P0/P1 落 feature，新 scheme；legacy 不动）

> 2026-12-18 · `scripts/feature_v2_stats.py`；新 profile `15m_1h_v2` / `1h_4h_v2`（`key_era: profile`, `schema_version: 2`, derived lookbacks 30h/30h/168h）；数据根 `/tmp/bs_15m_1h_v2`、`/tmp/bs_1h_4h_v2`（raw history 复制自原 shadow）；legacy `15m_1h`/`1h_4h` 与旧键不动。

## 15m_1h_v2 / BTCUSDT（n=1411）

- v2 present 100%；flow available 100%；rv24 100%；cvd_8 100%；divergence非空 25%
- derived last OI/LS/funding：100%/100%/100%；macro zones 平均 7.4；nearest support/resistance 覆盖 52%/100%

## 15m_1h_v2 / XAUTUSDT（n=1410）

- v2 present 100%；flow available 100%；rv24 100%；cvd_8 100%；divergence非空 39%
- derived last OI/LS/funding：100%/100%/100%；macro zones 平均 7.4；nearest support/resistance 覆盖 74%/78%

## 1h_4h_v2 / BTCUSDT（n=1089）

- v2 present 100%；flow available 100%；rv24 100%；cvd_8 100%；divergence非空 23%
- derived last OI/LS/funding：100%/100%/100%；macro zones 平均 6.3；nearest support/resistance 覆盖 67%/76%

## 1h_4h_v2 / XAUTUSDT（n=1089）

- v2 present 100%；flow available 100%；rv24 100%；cvd_8 100%；divergence非空 41%
- derived last OI/LS/funding：100%/100%/100%；macro zones 平均 7.2；nearest support/resistance 覆盖 64%/84%

## 结论

- **P0/P1 已落进正式 feature 层（新 scheme/profile；legacy 完全不动）**：新增 `15m_1h_v2` / `1h_4h_v2` profile（`key_era: profile`、`schema_version: 2`、derived lookbacks OI/LS 30h、funding 168h），`distill.py` 仅在 `schema_version >= 2` 时附加 `features.v2`；旧 `15m_1h`/`1h_4h` 的 distill/feature 输出、key/hash 不变（单测 `test_distill_v2.py` 覆盖；342 tests pass）。
- **构建完成**：4 个 v2 shadow（`/tmp/bs_15m_1h_v2` BTC 1411/XAUT 1410；`/tmp/bs_1h_4h_v2` BTC/XAUT 各 1089；~2min/个）；v2 present/flow/rv24/cvd_8/OI/LS/funding 均 100%；divergence 非空 23–41%；macro zones 平均 6.3–7.4；nearest support/resistance 覆盖 52–74% / 76–100%。
- **v2 字段**：`features.v2 = {version, flow, derived_series, vp}`：
  - `flow`: ret 1/4/8/24、taker/CVD 4/8/24 + divergence、large_trade z、volume z、candle CLV/wicks/body、rv24/range24/range_pos、rsi；
  - `derived_series`: OI 1/4/24h delta + pct、LS delta/pct/z、funding last/mean24/sum24/pct、liquidations available/count（仍 missing）；
  - `vp`: macro/micro 的 poc/vah/val/va_width_atr/zones（边界/width/strength/volume_share/side/dist/touches/holds/breaks/role）/nearest_support/resistance；`prior` 仍只在侧车 distill_v2（feature 窗口只含当前窗）。
  - **prior-window VP 与完整 zones 列表**仍留在 `/tmp/distill_v2` 侧车；是否/如何进 observation 由测试与策略决定。
- **下一步**：修 LLM raw 可观测性（raw/reasoning/usage/finish_reason/observation 落盘、失败重试不缓存、参数进 key）；然后把 v2 feature/observation 接到 read/classifier A/B（LLM 进不进按测试/策略）；order 层成本硬门槛已有结论，暂不扩几何。

# VA84 canonical rebuild (2026-12-20)

Decision: **VA 0.84 is canonical**. No revert to 0.68.

## Config changed

- `config/observation.yaml`: `volume_profile.value_area_ratio: 0.84`
- `config/timeframes/*/distill.yaml`: `structure.value_area_ratio: 0.84` (legacy profile configs aligned)
- `src/pipeline/observation/vp.py`: fallback default `0.84`
- `scripts/obs_snapshot_png.py`: recomputes macro VP at the configured ratio (default `0.84`)

## Data rebuild (local only — no raw re-fetch)

- Old VA68 canonical observations archived:
  - `data_15m_va68_obs/` (old 0.68 BTC/XAUT observations; plus partial rebuild) — **deleted 2026-12-21, no backup**
  - `data_15m_720d_va68_obs/` (old 0.68 720d observations) — **deleted 2026-12-21, no backup**
- Rebuilt with VA84:
  - canonical `data_15m/BTCUSDT/observation`: **34,645** (360d + late bars)
  - canonical `data_15m/XAUTUSDT/observation`: **24,414** (254d + late bars)
  - `data_15m_720d/BTCUSDT/observation`: **69,398**
- All kept observations use current profile hash `f11b69b2fe8d`.
- Removed 12,836 old-profile-hash duplicate-timestamp files from 720d; current 360d BTC files copied from 720d to canonical so 360d/720d share the same VA84 build.
- Raw history was not pulled or changed.

## Verification (results unchanged vs earlier VA84 research values)

| strategy | window | n | net R | PF | maxDD |
|---|---|---:|---:|---:|---:|
| B0 `macro_pullback_btc_v1` | canonical 360d | 11 | +14.668 | 4.99 | −2.43 |
| B0 | 720d | 25 | +18.711 | 2.27 | −6.24 |
| VP Role-Flip Short 4R | canonical 360d | 39 | +27.542 | 2.12 | −10.16 |
| VP Role-Flip Short 4R | 720d | 75 | +24.439 | 1.46 | −10.74 |
| XAUT EMA+VP union | canonical 254d | 35 | +20.167 | 1.90 | −7.63 |

- tests: **228 passed**; config_validate: 0 errors / 0 warnings.
- no live binding / live cycle / order changes.

## Still pending / notes

- `micro.vp` is kept at VA84; `levels` still consumes micro VP zones (one-VP cleanup not done yet). Earlier `micro.vp` idea remains a separate decision; not deleted.
- Old `strategy_decision` / `portfolio_outcome_audit` artifacts in `data_15m` were not rebuilt; observation rebuild only.
- Snapshot uses raw recompute at VA84; sample at 2026-12-19 00:00 UTC remains valid.
- Backups are local and gitignored; raw is source of truth.

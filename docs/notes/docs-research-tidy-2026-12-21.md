# Docs / research tidy audit — 2026-12-21

## What was stale (fixed)

- Root `README.md` still described the **old 30m two-strategy state** (B0 `ema_adx_band_btc_v1` + old XAUT `ema_macro_trend_xaut_v1`), old counts (34,564 / 24,332), old 48h timeout, old "all releases market", and old XAUT VP hybrid as "current best". Updated to current 2026-12-21 state:
  - 3 live-bound releases: BTC Trend Pullback Limit; XAUT Trend Pullback Short + XAUT VAL Reclaim Long.
  - data_15m counts 34,645 / 24,414; data_15m_720d 69,398; raw symlink; old data deleted.
  - 72h release audit horizon; live no timeout; no live start/orders; paper replay pending.
  - old docs/research demoted to historical links.
- `research/step4/README.md` and `docs/notes/main-vp-research.md` marked historical.
- `step4-btc-v1.md` / `step4-xaut-v1.md` already had historical banners (old 30m baseline).
- Old VA68/partial/Step4 data references were updated to "deleted 2026-12-21, no backup".

## Active (keep)

| path | role |
|---|---|
| `docs/notes/live-rollout-plan-2026-12-21.md` | current live rollout / preflight / rollback |
| `docs/notes/xaut-strategy-reset-2026-12.md` | XAUT reset + 3 assets |
| `docs/notes/strategy-reset-2026-12.md` | BTC reset history |
| `research/step5/` | BTC 720d research assets & reports (0.32MB tracked) |
| `research/step6/` | XAUT 254d research assets & reports (0.33MB tracked) |
| `docs/notes/live-a-design.md`, `multi-symbol-live.md`, `live-operations.md`, `order-management-architecture.md`, `logging-design.md`, `performance-metrics.md` | live architecture/ops |
| `config/strategies/btc_trend_pullback_limit_r1.yaml`, `xaut_trend_pullback_short_r1.yaml`, `xaut_val_reclaim_long_r1.yaml` | current releases |
| `docs/notes/data-cleanup-2026-12-21.md` | data cleanup record |

## Historical / low active value (keep or archive; not needed for live)

All of these are **tracked in git and in git history**:

| path | size | note |
|---|---:|---|
| `research/step4/` old reports (`reports/*.json`, 19 `.trades.csv`, 3 `.png`) | 16.9MB reports | old Step4 VP/B0/XAUT evidence; no live dependency |
| `research/step4/archive/logs-30m-20261220/*.jsonl` | 2.9MB | old 30m logs; low value; in commit `42d74d35a` |
| `research/step4/archive/paper_actual_xaut_20261216/ledger.jsonl` | ledger | old paper actual; in `abe874832` |
| `docs/archive/legacy-2026-12/` | 1.8MB | old platform docs; already archived |
| `research/step4/configs/` (130 configs) | 0.12MB | old grids; history only |

- These are small enough (total tracked research ~21MB, docs ~1.8MB) that **a git history rewrite is not worth it**.
- Removing them from HEAD does **not** remove them from git history; it only reduces checkout. If not strictly needed, keep as read-only archive.
- `research/step4/archive/logs...` / paper ledger / old CSV/PNG are the clearest "low active value" items; if user wants a smaller checkout, can drop them in a follow-up commit, but history can only be purged with `git filter-repo` (not recommended).

## Not in git (ignored; not in history)

| path | size | note |
|---|---:|---|
| `research/step5/data/` | 75M | local feature cache; rebuildable |
| `research/step6/data/` | 30M | local feature cache; rebuildable |
| `data_15m/` | 3.9G | live root; ignored |
| `data_15m_720d/` | 4.7G | BTC 720d research; ignored |
| `data_15m_720d/BTCUSDT/strategy_decision` | 155MB | research paper decisions; ignored |
| old VA68 / partial / Step4 archive | deleted | ignored; not in git |

## Recommendation

1. **Keep active docs/research and old research history tracked**; 20MB is negligible for remote; do not rewrite history.
2. **Do not add feature/data caches** to git (already ignored).
3. If a cleaner checkout is desired, delete only old logs/CSV/PNG from HEAD in a separate commit; still in history; no live/research impact.
4. **Root README was the real docs debt**; now fixed. Prefer root README + `docs/notes/live-rollout-plan` + per-asset reports over old roadmap/design docs for daily work.
5. Old Step4 docs/reports are historical references only; old targets are not benchmarks and not live-bound.

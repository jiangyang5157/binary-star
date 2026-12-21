> **2026-12-22 path rename:** data roots moved to `data/live_fut_15m` + `data/research/*`; this historical table uses pre-rename names. See [`data-layout-2026-12-22.md`](data-layout-2026-12-22.md).

# Data cleanup — 2026-12-21

User explicitly requested full deletion of old VA68 and partial/old-profile data, **no compression and no backup**.

## Deleted

| path | size | contents |
|---|---:|---|
| `data_15m_va68_obs/` | 6.6G | old VA68 BTC 34,564 obs, XAUT 24,332 obs, `canonical_va84_partial` 44,792 |
| `data_15m_720d_va68_obs/` | 5.2G | old 720d VA68 BTC 69,316 obs, `old_profile_hash_21fb` 12,836 |
| `data_15m_archived_step4_20261221/` | 231M | old Step4 decisions/audits (BTC 34,564 decisions + 35 audits; XAUT 24,332 decisions + 261 audits) — later deleted 2026-12-21 per user request |

- Total removed: **12.0G** (old VA68/partial 11.8G + archived Step4 231M).
- Disk used before: 265Gi; after: 253Gi; free before 166Gi → after 178Gi.
- No backup / no archive copy retained.
- These roots were local-only and ignored by git; no git-tracked files deleted.

## Kept

| path | size | notes |
|---|---:|---|
| `data_15m/` | 3.9G | live root: BTC 34,645 obs + XAUT 24,414 obs + raw history |
| `data_15m_720d/` | 4.7G | BTC 69,398 obs + 69,398 research decisions; raw history symlinked to data_15m |

## Consequence

- Old VA68/partial results can no longer be reproduced from these observations; rebuilding would require raw history and old profiles, and old profile hashes may not be reproducible.
- Current VA84 canonical / live-root observations and BTC 720d research observations are untouched.
- Docs that mention old VA68 paths are historical; the data is deleted as of 2026-12-21.

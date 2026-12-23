# 2026-12-23 — execution state-integrity fixes + canonical data root

## 1. Execution state-integrity fixes (commit `b631f13e7`)

All changes are code/ledger state-machine fixes, no live order required; tested with fake broker / failure injection.

| Item | Change | Test |
|---|---|---|
| broker reject / exception | `_maybe_enter` wraps entry placement; `None` / exception records `cancelled` (`broker_rejected` / `broker_error`) so no zombie `submitted` owner | `test_broker_reject_clears_zombie_submitted` |
| OCO idempotency | `BinanceMarginBroker.has_active_exit_orders()` checks active opposite-side orders; `_protect_open` verifies before placing, repairs `protected.ok` when OCO already exists; check failure does not risk a duplicate | `test_protect_existing_oco_is_idempotent` |
| Stop pending | after loop thread is quiescent, `LiveLoop.stop()` calls `runner.cancel_pending_for_stop()`; successful cancel records `cancelled`; fill race adopts/protects; unresolved pending/position now keeps the stopped loop registered, blocks mode switch / same-symbol restart | `test_stop_cancels_unfilled_pending_entry` |
| Down-time reconcile | `open` + unfilled owner is promoted to `filled` from broker position; `missing_position` rebuilds closing trade from broker trades via `recover_exit_event()` and records `closed`; uncertain recovery stays blocked (fail-closed) | `test_reconcile_recovers_trade_closed_while_loop_was_down` |

Additional guardrails:
- `_unresolved(loop)` = running/stopping/pending/position. Used by start admission and stop retention.
- Frontend locks mode switch and Start while a stopped session retains pending/open position.
- `stop_live` only removes a registry card when fully flat/stopped; unresolved cards remain for UI warning.
- OCO active-order check failure returns without placing a new OCO (retry next tick; avoids duplicate). Existing `protected.ok` path unchanged.

Known remaining limits (not fixed in this pass):
- `PaperBroker` has no trade history/liveness; Paper restart with an open position still lands `missing_position` (no recovery), now safely blocked rather than silently lost.
- `recover_exit_event` relies on `BinanceMarginBroker` trade history; fee/avg-entry precision issues from the review remain separate.
- `has_active_exit_orders` treats any matching active exit-side order with sufficient qty as protection; if there are unrelated manual orders of same side/qty, it will not place a second OCO (conservative).
- UI still has no Reconcile/Flatten button; unresolved sessions block switching and require manual investigation.

## 2. Canonical data root unification

Canonical root remains `data/live_fut_15m` (matches README/config); Gate default already points there.
Root provenance is recorded in `data/live_fut_15m/ROOT_MANIFEST.json` (gitignored) and every new Gate record now includes `root_provenance` (`scripts/experiment_gate.py`).

### Before → after

| Symbol | Before obs | After obs | First → last obs (UTC) | 15m history | 1h history |
|---|---:|---:|---|---:|---:|
| BTCUSDT | 34,793 | **69,546** | 2024-12-26 → 2026-12-22 | 71,026 | 17,756 |
| ETHUSDT | 37 | **68,187** | 2025-01-08 → 2026-12-22 | 69,778 | 17,444 |
| XAUTUSDT | 24,555 | 24,555 | 2026-04-09 → 2026-12-22 | 26,042 | 6,510 |

- BTC: added 34,753 missing observations from `data/research/btc_fut_15m_720d/BTCUSDT/observation` (hardlinks); 34,645 overlapping live files skipped after content-hash sample comparison (same).
- ETH: added 68,150 from `data/research/eth_fut_15m_720d/ETHUSDT/observation`; live already had 37 newer files.
- XAUT has no 720d research root; kept all 254d; not fabricated.
- Hardlinks mean no extra duplicate disk cost for backfilled files (`df` available unchanged ~174 GiB). Existing newer live observation files were never overwritten.
- Verification: ETH `research_audit` on unified root: `n=34 netR=31.806 avgR=0.935 PF=2.467` (matches no-timeout Gate).
- Gate ledger now records `root_provenance`: resolved root, observation count, first/last, observation filename SHA256, manifest SHA256, history rows/SHA256, git SHA.

### Cleanup
No destructive cleanup was done in this pass:
- `research/.../eth_fut_funding_v2.pkl` and `sol_features.pkl` are referenced by scan scripts; keep until those scripts are archived.
- `data/research/eth_fut_15m_2020_2026` is referenced by Step9 scripts/README; keep.
- Research observation trees now share inodes with the canonical live root; keeping them is free (hardlinks) and preserves research scripts.
- Candidate future cleanup (after confirming references): old Step9 2020–2026 root, untracked feature caches, `logs_archive`; record a manifest before deleting.

## 3. Verification
- Full suite after state fixes: **252 passed**.
- Full suite after Gate provenance patch: re-run to confirm.
- Server was not running at time of data work (no live state touched).

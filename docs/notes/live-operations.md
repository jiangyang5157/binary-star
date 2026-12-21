# Live operations — dashboard start/stop, caffeinate, overnight checks

## Start the dashboard (foreground, manageable in your terminal)

`run_dashboard.sh` only starts the **dashboard server**; it does NOT Arm/Start any live loop and does NOT place orders. Live starts only after you click Arm + per-symbol Start in `/live`.

```bash
cd /Users/yangjiang/workspace/binary-star
./scripts/run_dashboard.sh
```

- **No `ENABLE_REAL_LIVE` env**. The server boots `LIVE READY · UNARMED`.
- Open `http://127.0.0.1:8123/live` → **Arm live trading** → per-symbol **Start Live**.
- Run it in a Terminal tab you keep open; the server logs stay in that tab. **Ctrl-C stops the server** (live loops stop; existing positions are NOT auto-closed; SL/TP/OCO remain on Binance).
- `--no-caffeinate` skips the macOS sleep guard; `--help` prints usage.
- Do not run a second server for the same `data/live_fut_15m/` root (`data/live_fut_15m/live.lock` refuses a second live Start).

## Why caffeinate; does plugged-in power remove the need?

**Plugged in does not mean the Mac will not sleep.** macOS can still idle-sleep on AC.
`caffeinate` is the macOS utility that takes power assertions to keep it awake.

`caffeinate -s -w <pid>`:

| flag | meaning |
|---|---|
| `-s` | prevent **system sleep** while on **AC power** (ignored/ineffective on battery) |
| `-i` | prevent **idle sleep** (also useful on battery / without AC assertion) |
| `-w PID` | wait for that process to exit, then `caffeinate` exits too |

- It **does not start or keep the server alive**; it only prevents sleep while the target PID exists.
- If you start the server in the foreground with `./scripts/run_dashboard.sh`, the script already runs:
  `caffeinate -s -i -w $$ &` and then `exec` the server (same PID); when the server exits / Ctrl-C, caffeinate ends.
- `caffeinate` only works while **this Terminal process / Mac is running** and the Terminal stays open; closing the terminal or quitting the app can end the assertion. Keep the Terminal open.
- If you started the server some other way (no wrapper), find its PID and run a separate terminal command:
  ```bash
  pgrep -fl 'src.dashboard.server'
  caffeinate -s -i -w $(pgrep -f 'src.dashboard.server' | head -1)
  ```
  If the PID is wrong/stale, `-w` exits immediately; check `pgrep` first.
- `caffeinate -s` alone covers AC system sleep; with `-i` it also covers idle sleep. It is not a scheduler/daemon — your terminal process holds it.
- Plugged in is not enough by itself: check System Settings → Battery/Energy → “Prevent automatic sleeping when display is off” if you do not use caffeinate.

## Check status / logs

```bash
curl -s http://127.0.0.1:8123/api/live | python3 -m json.tool
curl -s http://127.0.0.1:8123/api/live | python3 -c 'import sys,json; d=json.load(sys.stdin); print({k:d.get(k) for k in ("available","armed","sessions")})'
curl -s http://127.0.0.1:8123/api/live | python3 -c 'import sys,json; d=json.load(sys.stdin); [print(s,x.get("running"),x.get("cycles"),x.get("position"),x.get("last_error"),x.get("blocked")) for s,x in d["sessions"].items()]'
lsof -nP -iTCP:8123 -sTCP:LISTEN
tail -f data/live_fut_15m/logs/app.jsonl
```

The `/live` page auto-refreshes every 15s and shows `status refreshed HH:MM:SS · auto 15s` (client time of the last successful /api/live load; not exchange/cycle time), blocked alerts, `last_error`, and stopped-open-position warnings. `/logs` auto-refreshes every 10s when enabled.

## Stop / disarm

- Per symbol: **Stop Live** (stops that loop only; does not close positions; OCO remains).
- Global: **Disarm live trading** (stops all loops; does not close positions).
- Or **Ctrl-C** in the Terminal running `./scripts/run_dashboard.sh` (graceful server exit; logs `live/stop`; loops stop; positions/OCO remain on Binance).
- **Do not Restart/Stop/Disarm while a pending order or open position is in flight** if avoidable; in-flight tick / timeout edge cases remain (review 2026-12-19). Overnight: leave both loops running.
- After Stop, the loop object may remain in `/api/live` as STOPPED with `position`/`owner` preserved; a red warning says the position is still open and not managed by that loop.

## Logs / archive

```bash
ls -lh data/logs/ data/logs/archive/
# Archive old logs only while server is STOPPED (server opens app.jsonl append-only):
mkdir -p data/logs/archive
mv data/live_fut_15m/logs/app.jsonl data/logs/archive/app-$(date -u +%Y%m%dT%H%MZ)-prelive.jsonl
```

- `log_event` auto-rotates `app.jsonl` at 10MB → `app.jsonl.1`; old `.1` is overwritten.
- Current analysis uses `data/live_fut_15m/logs/app.jsonl`; old pre-live log is kept in `data/logs/archive/` for reference.
- For long windows, `/api/logs` reads the latest 20,000 lines; the UI filters client-side. If the 24h count looks low, check `wc -l data/live_fut_15m/logs/app.jsonl` / archive.

## Overnight checklist

1. `./scripts/run_dashboard.sh` (keep Terminal open; caffeinate auto-started).
2. `/live` → **Arm live trading** → confirm.
3. BTCUSDT **Start Live** → confirm; XAUTUSDT **Start Live** → confirm.
4. Verify both sections are **RUNNING**, `cycles`/last cycle advance, no blocked/red alert, no `last_error`.
5. Confirm `/live` shows `updated …` changing (15s auto-refresh).
6. Leave both loops running; do not restart/stop with pending/open; next 30m cycle will appear at the next decision close.
7. Morning: open `/live`, `/logs` (check Errors/Warnings and run `?q=equity_error` / `blocked`), `/performance` → Actual — live.

## Relevant files

- `scripts/run_dashboard.sh` — foreground launcher + macOS caffeinate.
- `src/dashboard/server.py` — dashboard server (`--no-reload` required).
- `src/execution/live_loop.py` — per-symbol loop, Arm/Disarm, Start/Stop.
- `docs/notes/live-a-design.md`, `multi-symbol-live.md`, `performance-metrics.md` — design/limits.


## Equity refresh cadence (2026-12-20)

- `LiveLoop` fetches Binance cross equity **at Start (regardless of cap) and at each 30m decision cycle**; normal 15s ticks do NOT refresh equity anymore.
- With cap set, equity is display-only (risk base=cap). With cap blank, the cycle refresh happens before `runner.on_bar`, so any ENTER sizing uses fresh equity.
- `/api/live/preflight` / UI size preview no longer calls Binance; it uses the Start/cycle snapshot (`balance_usdt` from UI). Equity snapshot includes `equity_ts` and `equity_error`.
- UI equity helper shows `as of HH:MM:SS · Start / each cycle`. `status refreshed` is still the UI auto-refresh marker (15s), not equity freshness.
- Position polling still happens each tick; equity logging is now ~2 rows per symbol per cycle instead of ~8/min. Restart the server to apply code changes.


## Position price lane (2026-12-20)

- When a position is **pending**, `/live` shows dashed amber lane with planned entry/SL/TP (AWAITING FILL). When **open**, solid lane: SL ↔ entry ↔ TP, hollow entry + solid mark, P&L segment, protection status (SL/TP ARMED / OCO PENDING / OCO FAILED), and unrealized R (gross; not actual audit R). After **close**, a compact LAST CLOSED summary shows side/qty/exit reason/entry→exit/realized R (actual audit remains authoritative).
- Additive snapshot fields only: session `position` includes `stop_loss`, `take_profit`, `mark_price`, `mark_ts`; session adds `pending_order`, `last_closed`, `mark_price`, `mark_ts`. No new artifact, ledger, audit, or API path.
- Mark ticker is fetched only while a position is open or pending (one ticker call per 15s tick); flat ticks make no extra ticker call.
- If mark is unavailable: levels only (`mark unavailable — levels only`), no unrealized R.
- UX: SL label red / TP label green; price axis low→high (LONG SL-left/TP-right, SHORT TP-left/SL-right); entry = hollow ring, mark = solid dot; pending = dashed amber; open protection is an explicit text badge; read-only, no click action; title/aria-label for details; key values are always visible so color is never the only signal.
- Actual PnL/R remains the closed `execution_outcome_audit`; the lane is visual-only and is not persisted.


## Limit entries（2026-12-20; no live start yet）

- Release declares `order_types` / `default_order_type`; strategy chooses per `OrderIntent`. Current BTC/XAUT strategies remain **market**; B0 unchanged.
- `limit` uses `limit_price` + `pending_timeout_min` (profile 120m): resting order, fill only on touch, timeout cancels; **no auto fallback to market**.
- Market pending retains existing "newer ENTER replaces pending"; limit pending default is **hold** (`pending_limit_hold`), not cancel/replace.
- Partial limit fill: cancel remaining qty immediately; OCO on actual qty; actual audit uses actual fill.
- Restart with unfilled pending: runner cancels open orders + marks `restart_pending_cleanup`; never auto-resumes old entry.
- `/live` pending lane: `PENDING LIMIT`, limit price, expiry. Snapshot pending_order adds `order_type`, `limit_price`, `pending_timeout_min`, `expires_ts`.
- Do not Arm/Start for real orders until paper + small canary; limit/partial/cancel paths have not been run against real Binance margin.

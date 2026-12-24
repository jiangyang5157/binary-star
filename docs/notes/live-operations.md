# Live operations — 2026-12-24

> Current operator instructions. There is **no Arm/Disarm step** in the current
> dashboard. Live starts per symbol after credential availability and explicit
> confirmation. See [current-workflows.md](current-workflows.md) for the flow.

## Start the dashboard

```bash
cd /Users/yangjiang/workspace/binary-star
./scripts/run_dashboard.sh
```

- `run_dashboard.sh` starts only the dashboard server; it does not start a live
  loop and does not place orders.
- Open `http://127.0.0.1:8123/live`. Choose a symbol and press **Start Live**
  (explicit confirmation). Without Binance Spot Margin Cross credentials the
  page reports LIVE NOT CONFIGURED; Paper Live still works.
- Keep the Terminal open. The wrapper starts `caffeinate -s -i -w <pid>`; macOS
  can idle-sleep on AC without it. `--no-caffeinate` skips that guard.
- Do not run a second server for the same `data/live_fut_15m/` root:
  `data/live_fut_15m/live.lock` refuses a second live Start.
- Ctrl-C stops the server and the in-memory loops. Existing positions are
  **not** auto-closed; exchange SL/TP/OCO remains.

## Safety model / current rules

- One owner per symbol; a pending order or open position blocks a new entry in
  that symbol.
- One release per symbol today: BTCUSDT `btc_pdva_r1`, XAUTUSDT
  `xaut_pdva_short_r1` (both priority 10, `read_mode: none`).
- `market` entries: a newer ENTER can replace a pending market entry.
  A resting `limit` is held until fill/timeout and is not replaced by a newer
  ENTER (unless stopped/cancelled).
- Fixed SL/TP through OCO; no live position timeout; research audit can use its
  own declared horizon.
- Risk base = cap if set, else account equity; the cap is also the notional cap.
  No global daily-loss halt and no flatten-all.
- **Stop** stops new decisions for that symbol only; it does not close an open
  position. After Stop, an unresolved pending/position keeps the session card
  and blocks mode switching / same-symbol restart.
- Paper Live uses PaperBroker and a separate paper ledger; it never sends
  Binance orders. Real Live and Paper Live share the same decision/risk path.
- A confirmed LLM single-run LIMIT uses the independent margin OTOCO sender
  (working LIMIT + post-fill TP/SL OCO, both quantities = ticket qty). It does
  not use the LiveLoop/ExecutionRunner one-owner path and is not blocked by a
  normal live session, pending order or existing position.

## Check status / logs

```bash
curl -s http://127.0.0.1:8123/api/live | python3 -m json.tool
lsof -nP -iTCP:8123 -sTCP:LISTEN
tail -f data/live_fut_15m/logs/app.jsonl
```

- `/live` auto-refreshes; check a symbol's `running`/`cycles`, `pending`,
  `position`, `blocked`, `last_error`.
- `/logs` auto-refreshes while enabled; filter by symbol/level/flow.
- `Logs` uses `data/live_fut_15m/logs/app.jsonl`; `log_event` rotates at 10MB
  (`app.jsonl.1`). Older snapshots are in `logs_archive` / `data/logs/archive`.
- `/api/audits?basis=actual` and `/api/performance?basis=actual` are the real
  execution views; research counterfactual is separate.

## Stop / recovery

- Per symbol: **Stop Live** — stops that loop only; does not close a position.
- There is no global Disarm control. Stop each active symbol before switching
  mode; Ctrl-C stops the server. Never use a second server to take over.
- Avoid restarting/stopping with a pending order or open position when possible.
  On restart, an unfilled pending order is cancelled (`restart_pending_cleanup`);
  positions/OCO remain exchange-side.
- If the loop is stopped with a position still open, the card warns that the de
  facto position is no longer managed by that loop; SL/TP/OCO remain on Binance.
- Check `execution/protect ok=true` logs after fills. If OCO protection fails,
  the existing code attempts an emergency market close and logs the error.

## Overnight checklist

1. Start dashboard; open `/live`; confirm LIVE READY.
2. Start each desired symbol (explicit confirmation). Verify RUNNING, cycles
   advancing, no blocked/last_error.
3. Check `equity_usdt`, position/pending, and OCO protection where relevant.
4. Do not kill/restart the server with a pending order or open position unless
   necessary. Keep the Terminal and caffeinate alive.
5. Morning: `/live`, `/logs` (errors/warnings), `/audits` actual,
   `/performance` actual.

## Relevant files

- `scripts/run_dashboard.sh` — foreground launcher + macOS caffeinate
- `src/dashboard/server.py` — dashboard server (`--no-reload`)
- `src/execution/live_loop.py` — per-symbol LiveLoop (Start/Stop; legacy `arm_live` functions are not dashboard routes)
- `docs/notes/current-workflows.md` — current flow and artifact map
- `docs/IMPLEMENTATION_PROGRESS.md` — what is implemented, limitations

## Timing note

Current profile is `15m_1h_m15`: 15m decision grid, 1h macro, default loop tick
15s. Equity is fetched at Start and on decision cycles. Older 30m statements in
historical docs are not current.

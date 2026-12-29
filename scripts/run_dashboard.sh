#!/usr/bin/env bash
# Start the dashboard server in the foreground. No live/paper loop starts automatically.
# Ctrl-C stops the server cleanly (and stops any active loops without closing open positions).
# On macOS, keep the machine awake while this process lives with caffeinate.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

CAFFEINATE=1
case "${1:-}" in
  -h|--help)
    cat <<'EOF'
Usage: ./scripts/run_dashboard.sh [--no-caffeinate]

Starts the DASHBOARD at http://127.0.0.1:8123 in the foreground. No live or paper loop starts
automatically. Open /live, select Paper Live or Live, and click per-symbol Start (or Start All).
Ctrl-C stops the server cleanly. It does not start loops, place orders, or open a browser by itself.

On macOS, caffeinate -s -i -w <server pid> is started automatically so the machine
does not idle-sleep while the server is alive (on AC power). Use --no-caffeinate to skip.
EOF
    exit 0
    ;;
  --no-caffeinate) CAFFEINATE=0 ;;
  "") ;;
  *) echo "Unknown argument: $1 (use --help)" >&2; exit 2 ;;
esac

if [[ "$(uname -s)" == "Darwin" ]] && command -v caffeinate >/dev/null 2>&1 && [[ "$CAFFEINATE" == "1" ]]; then
  # -s: prevent system sleep on AC; -i: prevent idle sleep; -w $$: wait for this PID.
  # exec keeps the same PID, so caffeinate exits when the server exits / Ctrl-C.
  caffeinate -s -i -w $$ &
fi

exec python3 -m src.dashboard.server --host 127.0.0.1 --port 8123 --no-reload

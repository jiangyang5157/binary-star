#!/usr/bin/env bash
# Start the dashboard server in the foreground (no env flag). This does NOT Arm/Start live.
# Ctrl-C stops the server. It boots UNARMED; no live loop/order starts automatically.
# On macOS, keep the machine awake while this process lives with caffeinate.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

CAFFEINATE=1
case "${1:-}" in
  -h|--help)
    cat <<'EOF'
Usage: ./scripts/run_dashboard.sh [--no-caffeinate]

Starts the DASHBOARD at http://127.0.0.1:8123 in the foreground. No ENABLE_REAL_LIVE env is needed:
the server boots UNARMED and starts NO live loop. Open /live -> Arm live trading -> per-symbol Start Live to trade.
Ctrl-C stops the server. It does not Arm, Start, place orders, or open a browser by itself.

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

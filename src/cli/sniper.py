#!/usr/bin/env python3
"""CLI for the sniper daemon (``python run.py sniper``)."""
import argparse
import json
import os
import sys

from dotenv import load_dotenv

_PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

load_dotenv()

from src.sniper.daemon import SniperDaemon
from src.utils.logger_utils import setup_logger

logger = setup_logger("SniperDaemon")


def _build_arg_parser() -> argparse.ArgumentParser:
    """CLI for the daemon when invoked directly (``python -m src.cli.sniper``).

    Kept in sync with ``run.py``'s ``sniper`` subcommand, which is the documented
    entry point.  `--llm` was missing here while `--trade`'s help promised
    "Enable automated margin trading": invoking the daemon directly with `--trade`
    therefore ran in OBSERVE-ONLY and placed no orders, silently, because
    `SniperDaemon.__init__` reads `getattr(args, 'llm', False)`.
    """
    parser = argparse.ArgumentParser(description="BinaryStar Sniper Daemon")
    parser.add_argument("--symbol", type=str, required=True, help="Trading pair prefix(es), CSV for multiple (e.g. BTC,XAUT)")
    parser.add_argument("--llm", action="store_true", default=False,
                        help="Enable AI session dispatch on trigger. Without this, signals are "
                             "evaluated and logged but no LLM tokens are spent.")
    parser.add_argument("--trade", nargs='?', const=True, default=False, type=float,
                        help="Enable automated margin trading (implies --llm). Optionally specify "
                             "manual balance (e.g. --trade 1000). Without a value, uses real Binance "
                             "cross-margin balance.")
    parser.add_argument("--risk-per-trade", type=float, default=None,
                        help="Override risk_per_trade config (decimal, e.g. 0.005 = 0.5%%).")
    from src.utils.pipeline_utils import add_data_path_argument
    add_data_path_argument(parser)
    return parser


def _resolve_modes(args):
    """`--trade` implies `--llm`, matching run.py's sniper subcommand."""
    if args.trade and not args.llm:
        args.llm = True
        logger.info("--trade implies --llm | enabling AI session dispatch")
    return args


def main():
    args = _resolve_modes(_build_arg_parser().parse_args())

    if not args.path:
        args.path = "data/prod"

    # ── Singleton guard: prevent multiple daemon instances ──
    from src.utils.path_utils import resolve_project_root
    _state_path = os.path.join(resolve_project_root(), args.path, ".sniper_state.json")
    if os.path.exists(_state_path):
        try:
            with open(_state_path) as f:
                state = json.load(f)
            if state.get("running"):
                pid = state.get("pid")
                if pid:
                    try:
                        os.kill(pid, 0)  # signal 0 = existence check, no signal sent
                        logger.error(
                            "Sniper already running (PID %d, symbols=%s). "
                            "Stop it first or use the dashboard UI.",
                            pid, state.get("symbols", []),
                        )
                        sys.exit(1)
                    except OSError:
                        logger.warning("Clearing stale sniper lock for dead PID %d", pid)
        except (json.JSONDecodeError, KeyError):
            pass

    daemon = SniperDaemon(args)
    daemon.run_forever()

if __name__ == "__main__":
    main()

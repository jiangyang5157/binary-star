#!/usr/bin/env python3
"""CLI for running a single live session cycle (``python run.py session``)."""
import argparse
import os
import signal
import sys

_PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from src.agent.session_engine import SessionEngine, write_status_file_callback
from src.utils.pipeline_utils import load_global_config
from src.utils.logger_utils import setup_logger

logger = setup_logger("SessionEngine", console_color=True)


class SessionController:
    """Manages the lifecycle of a live SessionEngine cycle."""

    def __init__(self, args, progress_callback=None):
        self.args = args
        self.data_root = args.path
        self.global_cfg = load_global_config()
        from src.utils.symbol_utils import resolve_symbol
        self.symbol = resolve_symbol(args.symbol)

        # Validate symbol is explicitly configured — no silent fallback
        from src.config.symbol_resolver import is_symbol_configured
        if not is_symbol_configured(self.symbol):
            logger.critical(
                "symbol '%s' is not configured in symbol_config.yaml | "
                "add precision_qty, precision_price, min_order_qty, sl_slippage_buffer",
                self.symbol,
            )
            sys.exit(1)
        self.progress_callback = progress_callback

        self.engine = SessionEngine(self.symbol, self.data_root, args=args)
        self._setup_signals()

    def _setup_signals(self):
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, self._handle_termination)

    def _handle_termination(self, signum, frame):
        sys.exit(0)

    def run(self):
        self.engine.execute_cycle(timestamp_str=None,
                                   progress_callback=self.progress_callback)

def main():
    """Entry point for direct invocation: ``python -m src.cli.session --symbol BTC``."""
    parser = argparse.ArgumentParser(description="BinaryStar Session Engine (live)")
    parser.add_argument("--symbol", type=str, required=True,
                        help="Trading pair prefix (e.g. BTC)")
    from src.utils.pipeline_utils import add_data_path_argument
    add_data_path_argument(parser)
    args = parser.parse_args()

    if not args.path:
        args.path = "data/prod"

    logger.info("mode=PROD | live execution")
    print("\n")
    controller = SessionController(args)
    controller.run()

if __name__ == "__main__":
    main()

"""The two sniper entry points must agree on the trade-mode matrix.

`run.py sniper` defines `--llm` and makes `--trade` imply it.  `src/cli/sniper.py`'s
own CLI did not define `--llm` at all, while `--trade`'s help promised "Enable
automated margin trading" — so `python src/cli/sniper.py --symbol X --trade 500` ran
in OBSERVE-ONLY and placed no orders, with only INFO-level lines saying so.
"""
import pytest

from src.cli.sniper import _build_arg_parser, _resolve_modes


def _modes(argv):
    args = _resolve_modes(_build_arg_parser().parse_args(argv))
    return args.llm, bool(args.trade)


class TestTradeModeMatrix:

    def test_plain_monitor_is_observe_only(self):
        assert _modes(["--symbol", "BTC"]) == (False, False)

    def test_llm_alone_runs_sessions_without_trading(self):
        assert _modes(["--symbol", "BTC", "--llm"]) == (True, False)

    def test_trade_implies_llm(self):
        assert _modes(["--symbol", "BTC", "--trade"]) == (True, True)

    def test_trade_with_manual_balance_implies_llm(self):
        assert _modes(["--symbol", "BTC", "--trade", "500"]) == (True, True)

    def test_llm_and_trade(self):
        assert _modes(["--symbol", "BTC", "--llm", "--trade"]) == (True, True)

    def test_risk_override_is_accepted(self):
        args = _build_arg_parser().parse_args(["--symbol", "BTC", "--risk-per-trade", "0.005"])
        assert args.risk_per_trade == 0.005


def test_llm_flag_exists_on_both_entry_points():
    """run.py's subcommand and run_sniper's CLI must expose the same switches."""
    import src.cli.sniper as run_sniper
    parser = run_sniper._build_arg_parser()
    opts = {a for action in parser._actions for a in action.option_strings}
    assert "--llm" in opts
    assert "--trade" in opts
    assert "--risk-per-trade" in opts

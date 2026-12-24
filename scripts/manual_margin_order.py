#!/usr/bin/env python3
"""Operator / mobile-assisted CLI for Binance Spot Cross Margin orders.

Safety contract:
- Every mutating subcommand (otoco / oco / cancel / close) defaults to DRY-RUN.
- Live orders are ONLY sent when ``--execute`` is explicitly passed.
- Thin wrapper over ``src.execution.manual_margin`` (shared single source of truth).

Examples:
  python3 scripts/manual_margin_order.py status BTCUSDT
  python3 scripts/manual_margin_order.py otoco BTCUSDT long --entry 48500 --sl 47900 --tp 50000 --cap 800 --risk 1
  python3 scripts/manual_margin_order.py otoco BTCUSDT long --entry 48500 --sl 47900 --tp 50000 --qty 0.0118 --execute
  python3 scripts/manual_margin_order.py oco BTCUSDT --sl 47900 --tp 50000
  python3 scripts/manual_margin_order.py oco BTCUSDT --sl 47900 --tp 50000 --execute
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.execution.manual_margin import (  # noqa: E402
    ManualOrderError,
    cancel_open_orders,
    close_position_market,
    execute_attach_oco,
    execute_otoco,
    get_symbol_status,
    plan_attach_oco,
    plan_otoco,
)


def _dump(payload: dict) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Safe Binance Spot Cross Margin CLI (defaults to --dry-run)."
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    p_st = sub.add_parser("status", help="Read-only Binance margin position & open orders.")
    p_st.add_argument("symbol", help="Symbol, e.g. BTCUSDT or BTC")

    p_ot = sub.add_parser(
        "otoco",
        help="Independent native OTOCO (LIMIT + post-fill TP/SL OCO; ignores existing position).",
    )
    p_ot.add_argument("symbol", help="Symbol, e.g. BTCUSDT or BTC")
    p_ot.add_argument("side", choices=["long", "short", "LONG", "SHORT"], help="Trade side")
    p_ot.add_argument("--entry", type=float, required=True, help="LIMIT entry price")
    p_ot.add_argument("--sl", type=float, required=True, help="Stop-loss trigger price")
    p_ot.add_argument("--tp", type=float, required=True, help="Take-profit price")
    p_ot.add_argument("--qty", type=float, default=None, help="Explicit base quantity")
    p_ot.add_argument("--cap", type=float, default=None, help="Capital USDT for risk sizing")
    p_ot.add_argument("--risk", type=float, default=None, help="Risk pct of cap for risk sizing (e.g. 1.0 = 1%%)")
    p_ot.add_argument("--no-ticker", action="store_true", help="Skip live ticker check during dry-run")
    p_ot.add_argument("--execute", action="store_true", help="Actually send the live order to Binance")

    p_oco = sub.add_parser(
        "oco",
        help="Attach OCO TP/SL to an existing naked Binance Cross Margin position.",
    )
    p_oco.add_argument("symbol", help="Symbol, e.g. BTCUSDT or BTC")
    p_oco.add_argument("--sl", type=float, required=True, help="Stop-loss trigger price")
    p_oco.add_argument("--tp", type=float, required=True, help="Take-profit price")
    p_oco.add_argument("--qty", type=float, default=None, help="Optional qty override (default: auto from live position)")
    p_oco.add_argument("--side", choices=["long", "short", "LONG", "SHORT"], default=None,
                       help="Optional side override/assertion")
    p_oco.add_argument("--execute", action="store_true", help="Actually place the live OCO on Binance")

    p_can = sub.add_parser("cancel", help="Cancel open margin orders (or one OCO/OTOCO order list).")
    p_can.add_argument("symbol", help="Symbol, e.g. BTCUSDT or BTC")
    p_can.add_argument("--order-list-id", type=int, default=None, help="Specific OCO/OTOCO orderListId")
    p_can.add_argument("--execute", action="store_true", help="Actually cancel on Binance")

    p_cl = sub.add_parser("close", help="Cancel open orders and market-close the symbol position.")
    p_cl.add_argument("symbol", help="Symbol, e.g. BTCUSDT or BTC")
    p_cl.add_argument("--keep-orders", action="store_true", help="Do not cancel open orders first")
    p_cl.add_argument("--execute", action="store_true", help="Actually market-close on Binance")
    return p


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        if args.cmd == "status":
            _dump({"mode": "read_only", "status": get_symbol_status(args.symbol)})
            return 0

        if args.cmd == "otoco":
            plan = plan_otoco(
                args.symbol,
                args.side,
                entry=args.entry,
                stop_loss=args.sl,
                take_profit=args.tp,
                qty=args.qty,
                cap_usdt=args.cap,
                risk_pct=args.risk,
                fetch_ticker=not args.no_ticker,
            )
            if not args.execute:
                _dump({"mode": "dry_run", "note": "Pass --execute to submit live order", "plan": plan})
                return 0
            _dump({"mode": "executed", "result": execute_otoco(plan)})
            return 0

        if args.cmd == "oco":
            plan = plan_attach_oco(
                args.symbol,
                stop_loss=args.sl,
                take_profit=args.tp,
                qty=args.qty,
                side=args.side,
            )
            if not args.execute:
                _dump({"mode": "dry_run", "note": "Pass --execute to place live OCO", "plan": plan})
                return 0
            _dump({"mode": "executed", "result": execute_attach_oco(plan)})
            return 0

        if args.cmd == "cancel":
            status = get_symbol_status(args.symbol)
            if not args.execute:
                _dump({
                    "mode": "dry_run",
                    "note": "Pass --execute to cancel on Binance",
                    "order_list_id": args.order_list_id,
                    "current_status": status,
                })
                return 0
            _dump({
                "mode": "executed",
                "result": cancel_open_orders(args.symbol, order_list_id=args.order_list_id),
            })
            return 0

        if args.cmd == "close":
            status = get_symbol_status(args.symbol)
            if not args.execute:
                _dump({
                    "mode": "dry_run",
                    "note": "Pass --execute to market-close on Binance",
                    "cancel_orders_first": not args.keep_orders,
                    "current_status": status,
                })
                return 0
            _dump({
                "mode": "executed",
                "result": close_position_market(
                    args.symbol, cancel_orders_first=not args.keep_orders
                ),
            })
            return 0

        raise ManualOrderError(f"unknown command: {args.cmd}")
    except ManualOrderError as exc:
        _dump({"error": str(exc)})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

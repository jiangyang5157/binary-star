"""API endpoints for audit data and performance metrics."""
import json
import logging
import concurrent.futures
from pathlib import Path

from fastapi import APIRouter, Query

from src.dashboard.api._utils import _resolve_data_root, _extract_version
from src.utils.pipeline_utils import load_combined_config

router = APIRouter(prefix="/api")


def _find_audit_files(data_root: str, symbol: str | None = None) -> list[Path]:
    """Discover audit JSON files in {data_root}/audits/."""
    audits_dir = Path(data_root) / "audits"
    if not audits_dir.exists():
        return []
    files = sorted(audits_dir.glob("*_audit_*.json"), reverse=True)
    if symbol:
        files = [f for f in files if symbol.upper() in f.name.upper()]
    return files



def _get_risk_per_trade() -> float:
    """Load risk_per_trade from the combined config."""
    return float(
        load_combined_config()
        .get('trade_management', {})
        .get('risk_per_trade')
        or 0.005
    )


def _compute_pnl(entry_price: float, opinion: str, tp_sl_result: str,
                 take_profit: float, stop_loss: float,
                 exit_price: float, risk_per_trade: float = 0.005) -> float:
    """Simulated account-level P&L percentage via position sizing.

        sl_distance = |entry - stop_loss|
        directional_move = signed price delta in trade direction
        account_pnl_pct = risk_per_trade * 100 * directional_move / sl_distance

    Uses TP/SL prices directly for hit results (price_at_t1 is the final
    close of the audit window, irrelevant if the position was already closed).
    """
    if entry_price <= 0 or stop_loss <= 0 or entry_price == stop_loss:
        return 0.0

    # Use the exact TP/SL price when the trade closed at one of those
    if tp_sl_result == "TP_HIT" and take_profit > 0:
        close_price = take_profit
    elif tp_sl_result == "SL_HIT" and stop_loss > 0:
        close_price = stop_loss
    else:
        close_price = exit_price

    sl_distance = abs(entry_price - stop_loss)
    price_delta = close_price - entry_price

    if opinion == "BULLISH":
        directional_move = price_delta
    elif opinion == "BEARISH":
        directional_move = -price_delta
    else:
        return 0.0

    return risk_per_trade * 100.0 * directional_move / sl_distance


def _new_audit_latest(symbol: str) -> dict | None:
    """读 storage/prod/<SYMBOL>/audit/<latest>/audit.json。"""
    from src.utils.path_utils import resolve_project_root

    base = Path(resolve_project_root()) / "storage" / "prod" / symbol.upper() / "audit"
    if not base.is_dir():
        return None
    for d in sorted((p for p in base.iterdir() if p.is_dir()), reverse=True):
        payload = _read_json_file(d / "audit.json")
        if payload is not None:
            return payload
    return None


def _read_json_file(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
    except Exception:
        return None


def _new_audit_trades(symbols: list[str], strategy: str | None) -> list[dict]:
    """把新 audit 的 trades 映射成旧 /api/trades 形状。"""
    out: list[dict] = []
    for sym in symbols:
        audit = _new_audit_latest(sym)
        if not audit:
            continue
        for name, bucket in (audit.get("by_strategy") or {}).items():
            if strategy and name != strategy:
                continue
            for t in bucket.get("trades") or []:
                result = t.get("result") or {}
                order = t.get("order") or {}
                reason = str(result.get("exit_reason") or "").upper()
                if result.get("filled") is False or reason == "NO_FILL":
                    tp_sl = "NEITHER"
                elif reason == "TP":
                    tp_sl = "TP_HIT"
                elif reason == "SL":
                    tp_sl = "SL_HIT"
                else:
                    tp_sl = "NEITHER"
                from datetime import datetime, timezone
                ts = t.get("timestamp")
                at = datetime.fromtimestamp(ts / 1000, tz=timezone.utc).isoformat() if ts else ""
                out.append({
                    "time": at,
                    "symbol": sym,
                    "strategy_id": name,
                    "opinion": "BULLISH" if order.get("direction") == "LONG" else "BEARISH",
                    "confidence": None,
                    "is_filled": bool(result.get("filled")),
                    "tp_sl_result": tp_sl,
                    "pnl_pct": result.get("pnl_r"),
                    "bars_held": result.get("bars_held"),
                })
    out.sort(key=lambda r: r["time"])
    return out


@router.get("/performance")
def get_performance(symbol: str | None = None, strategy: str | None = None):
    """新架构：从最新 audit 聚合 KPI 与 equity（R 计），可按策略筛选。"""
    from src.pipeline.symbol_config import all_symbols

    symbols = [symbol.upper()] if symbol else all_symbols()
    trades = _new_audit_trades(symbols, strategy)
    strategies = set()
    for sym in symbols:
        audit = _new_audit_latest(sym)
        if audit:
            strategies.update((audit.get("by_strategy") or {}).keys())
    strategies = sorted(strategies)
    if not trades:
        return {
            "net_pnl_pct": 0.0, "win_rate": 0.0, "max_drawdown_pct": 0.0,
            "calmar_ratio": 0.0, "total_sessions": 0, "total_audited": 0,
            "total_filled": 0, "total_wins": 0, "total_losses": 0,
            "avg_confidence": 0.0, "equity_curve": [], "strategies": [],
            "unit": "R",
        }
    filled = [t for t in trades if t["is_filled"] and t["pnl_pct"] is not None]
    wins = [t for t in filled if t["tp_sl_result"] == "TP_HIT"]
    losses = [t for t in filled if t["tp_sl_result"] == "SL_HIT"]
    win_rate = (len(wins) / len(filled) * 100) if filled else 0.0

    eq = 0.0
    peak = 0.0
    max_dd = 0.0
    curve = []
    for t in trades:
        if t["is_filled"] and t["pnl_pct"] is not None:
            eq += float(t["pnl_pct"])
        peak = max(peak, eq)
        max_dd = max(max_dd, peak - eq)
        curve.append({"time": t["time"], "cumulative_pnl_pct": round(eq, 3)})
    net = round(eq, 3)
    max_dd = round(max_dd, 3)
    calmar = round(net / max_dd, 2) if max_dd > 0 else 0.0
    return {
        "net_pnl_pct": net,
        "win_rate": round(win_rate, 1),
        "max_drawdown_pct": max_dd,
        "calmar_ratio": calmar,
        "total_sessions": len(trades),
        "total_audited": len(trades),
        "total_filled": len(filled),
        "total_wins": len(wins),
        "total_losses": len(losses),
        "avg_confidence": 0.0,
        "equity_curve": curve,
        "strategies": strategies,
        "unit": "R",
    }


@router.get("/trades")
def get_trades(symbol: str | None = None, strategy: str | None = None):
    """新架构：最新 audit 的逐笔交易（可按策略筛选）。"""
    from src.pipeline.symbol_config import all_symbols

    symbols = [symbol.upper()] if symbol else all_symbols()
    return {"trades": _new_audit_trades(symbols, strategy)}


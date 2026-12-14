"""API endpoints for audit data and performance metrics."""
import json
import logging
import concurrent.futures
from pathlib import Path

from fastapi import APIRouter, Query

from src.dashboard.api._utils import _resolve_data_root, _extract_version

router = APIRouter(prefix="/api")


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


def _match_run(symbol: str, ts_ms: int | None) -> str | None:
    """把交易时间戳映射到 pipeline run 目录（取最近的 <= ts 的 run）。"""
    if not ts_ms:
        return None
    from src.utils.path_utils import resolve_project_root
    runs = Path(resolve_project_root()) / "storage" / "prod" / symbol.upper() / "runs"
    if not runs.is_dir():
        return None
    best = None
    for d in runs.iterdir():
        if not d.is_dir():
            continue
        try:
            import datetime as _dt
            run_ms = _dt.datetime.strptime(d.name, "%Y%m%d_%H%M%S").replace(
                tzinfo=_dt.timezone.utc).timestamp() * 1000
        except ValueError:
            continue
        if run_ms <= ts_ms and (best is None or run_ms > best[0]):
            best = (run_ms, d.name)
    return best[1] if best else None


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
                    "run_id": _match_run(sym, ts),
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


"""API endpoints for audit data and performance metrics."""
import json
import logging
import os
import concurrent.futures
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query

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


@router.get("/performance")
def get_performance(
    data_root: str = Query(""),
    symbol: str | None = None,
):
    data_root = _resolve_data_root(data_root)
    """Aggregated performance metrics from all audit files.

    Returns KPIs and equity curve data for dashboard rendering.
    """
    risk_per_trade = _get_risk_per_trade()

    audit_files = _find_audit_files(data_root, symbol)

    records = []
    for f in audit_files:
        try:
            data = json.loads(f.read_text())
            outcome = data.get("market_outcome", {})
            session = data.get("session", {})
            decision = session.get("final_decision", {})
            opinion = (decision.get("opinion") or "").upper()

            if opinion not in ("BULLISH", "BEARISH", "NEUTRAL"):
                continue

            tp_params = decision.get("tactical_parameters", {})
            entry_price = float(tp_params.get("entry") or 0)
            is_filled = outcome.get("is_filled", False)
            tp_sl_result = outcome.get("tp_sl_result", "NEITHER")
            forensics = outcome.get("market_forensics") or {}
            exit_price = float(forensics.get("price_at_t1") or entry_price)

            pnl = _compute_pnl(
                entry_price=entry_price,
                opinion=opinion,
                tp_sl_result=tp_sl_result,
                take_profit=float(tp_params.get("take_profit") or 0),
                stop_loss=float(tp_params.get("stop_loss") or 0),
                exit_price=exit_price,
                risk_per_trade=risk_per_trade,
            )

            records.append({
                "time": session.get("observation", {}).get("observed_at", ""),
                "symbol": session.get("observation", {}).get("symbol", ""),
                "opinion": opinion,
                "confidence": decision.get("confidence_score", 0),
                "is_filled": is_filled,
                "tp_sl_result": tp_sl_result,
                "pnl_pct": round(pnl, 2),
            })
        except Exception:
            continue

    if not records:
        return {
            "net_pnl_pct": 0.0,
            "win_rate": 0.0,
            "max_drawdown_pct": 0.0,
            "calmar_ratio": 0.0,
            "total_sessions": 0,
            "total_audited": 0,
            "total_filled": 0,
            "total_wins": 0,
            "total_losses": 0,
            "avg_confidence": 0.0,
            "equity_curve": [],
        }

    # Sort chronologically for equity curve
    records.sort(key=lambda r: r["time"])

    # Compute KPIs
    filled = [r for r in records if r["is_filled"]]
    wins = [r for r in filled if r["tp_sl_result"] == "TP_HIT"]
    losses = [r for r in filled if r["tp_sl_result"] == "SL_HIT"]

    total_filled = len(filled)
    total_wins = len(wins)
    win_rate = (total_wins / total_filled * 100) if total_filled > 0 else 0.0

    # Cumulative equity curve + drawdown
    eq = 1.0
    peak = 1.0
    max_dd = 0.0
    equity_curve = []

    for r in records:
        if r["is_filled"]:
            eq *= (1 + r["pnl_pct"] / 100.0)
        if eq > peak:
            peak = eq
        dd = (peak - eq) / peak if peak > 0 else 0.0
        max_dd = max(max_dd, dd)
        equity_curve.append({
            "time": r["time"],
            "cumulative_pnl_pct": round((eq - 1) * 100, 2),
        })

    net_pnl_pct = round((eq - 1) * 100, 2)
    max_drawdown_pct = round(max_dd * 100, 2)
    calmar = round(net_pnl_pct / max_drawdown_pct, 2) if max_drawdown_pct > 0 else 0.0

    confidences = [r["confidence"] for r in records if r["confidence"] is not None and r["confidence"] >= 0]
    avg_confidence = round(sum(confidences) / len(confidences), 1) if confidences else 0.0

    return {
        "net_pnl_pct": net_pnl_pct,
        "win_rate": round(win_rate, 1),
        "max_drawdown_pct": max_drawdown_pct,
        "calmar_ratio": calmar,
        "total_sessions": len(records),
        "total_audited": len(records),
        "total_filled": total_filled,
        "total_wins": total_wins,
        "total_losses": len(losses),
        "avg_confidence": avg_confidence,
        "equity_curve": equity_curve,
    }


@router.get("/trades")
def get_trades(
    data_root: str = Query(""),
    symbol: str | None = None,
):
    data_root = _resolve_data_root(data_root)
    """Return individual trade records from all audit files for charting.

    Each record includes time, symbol, opinion, confidence, fill status,
    TP/SL result, P&L, and projected holding hours.
    """
    risk_per_trade = _get_risk_per_trade()

    audit_files = _find_audit_files(data_root, symbol)
    trades = []

    for f in audit_files:
        try:
            data = json.loads(f.read_text())
            outcome = data.get("market_outcome", {})
            session = data.get("session", {})
            decision = session.get("final_decision", {})
            opinion = (decision.get("opinion") or "").upper()

            if opinion not in ("BULLISH", "BEARISH", "NEUTRAL"):
                continue

            obs = session.get("observation", {}) or {}
            session_filename = None
            try:
                from datetime import datetime as _dt
                ts = _dt.fromisoformat(str(obs.get("observed_at", "")).replace("Z", "+00:00"))
                candidate = f"{obs.get('symbol', '')}_session_{ts.strftime('%Y%m%d_%H%M%S')}.json"
                if (Path(data_root) / "sessions" / candidate).is_file():
                    session_filename = candidate
            except (TypeError, ValueError):
                session_filename = None

            tp_params = decision.get("tactical_parameters", {})
            entry_price = float(tp_params.get("entry") or 0)
            is_filled = outcome.get("is_filled", False)
            tp_sl_result = outcome.get("tp_sl_result", "NEITHER")
            forensics = outcome.get("market_forensics") or {}
            exit_price = float(forensics.get("price_at_t1") or entry_price)
            metrics = outcome.get("trade_execution_metrics") or {}

            pnl = None
            if is_filled:
                pnl = _compute_pnl(
                    entry_price=entry_price,
                    opinion=opinion,
                    tp_sl_result=tp_sl_result,
                    take_profit=float(tp_params.get("take_profit") or 0),
                    stop_loss=float(tp_params.get("stop_loss") or 0),
                    exit_price=exit_price,
                    risk_per_trade=risk_per_trade,
                )

            trades.append({
                "time": session.get("observation", {}).get("observed_at", ""),
                "symbol": session.get("observation", {}).get("symbol", ""),
                "opinion": opinion,
                "confidence": decision.get("confidence_score", 0),
                "is_filled": is_filled,
                "tp_sl_result": tp_sl_result,
                "pnl_pct": round(pnl, 2) if pnl is not None else None,
                "projected_holding_hours": tp_params.get("projected_holding_hours") or 0,
                # The audit file is not the session file: derive the session
                # filename from the embedded observation when it still exists.
                "session_filename": session_filename,
                "audit_filename": f.name,
                "detail_filename": session_filename or f.name,
                "version": _extract_version(session),
                "mfe_efficiency_pct": metrics.get("mfe_efficiency_pct") if metrics else None,
                "mae_stress_tier": metrics.get("mae_stress_tier") if metrics else None,
            })
        except Exception:
            continue

    trades.sort(key=lambda t: t["time"])
    return {"trades": trades, "total": len(trades)}


@router.get("/audits")
def list_audits(
    data_root: str = Query(""),
    symbol: str | None = None,
    limit: int = 50,
):
    """List audit summaries for the dashboard session table."""
    data_root = _resolve_data_root(data_root)
    risk_per_trade = _get_risk_per_trade()
    files = _find_audit_files(data_root, symbol)
    results = []
    for f in files[:limit]:
        try:
            audit = json.loads(f.read_text())
            session = audit.get("session", {})
            decision = session.get("final_decision", {})
            outcome = audit.get("market_outcome", {})
            forensics = outcome.get("market_forensics", {})
            metrics = outcome.get("trade_execution_metrics", {})
            verdict = outcome.get("forensic_verdict", {})

            opinion = (decision.get("opinion") or "").upper()
            tp_params = decision.get("tactical_parameters", {})
            entry_price = float(tp_params.get("entry") or 0)
            is_filled = outcome.get("is_filled", False)
            tp_sl_result = outcome.get("tp_sl_result", "NEITHER")

            pnl = 0.0
            if is_filled and entry_price > 0:
                exit_price = float(forensics.get("price_at_t1") or entry_price)
                pnl = _compute_pnl(
                    entry_price=entry_price,
                    opinion=opinion,
                    tp_sl_result=tp_sl_result,
                    take_profit=float(tp_params.get("take_profit") or 0),
                    stop_loss=float(tp_params.get("stop_loss") or 0),
                    exit_price=exit_price,
                    risk_per_trade=risk_per_trade,
                )

            results.append({
                "filename": f.name,
                "symbol": session.get("observation", {}).get("symbol", ""),
                "observed_at": session.get("observation", {}).get("observed_at", ""),
                "opinion": opinion or "UNKNOWN",
                "confidence": decision.get("confidence_score"),
                "version": _extract_version(session),
                "tactical": tp_params,
                "audit": {
                    "is_filled": is_filled,
                    "tp_sl_result": tp_sl_result,
                    "pnl_pct": round(pnl, 2),
                    "mfe_pct": forensics.get("max_favorable_runup_pct") if forensics else None,
                    "mae_pct": forensics.get("max_adverse_drawdown_pct") if forensics else None,
                    "actual_holding_hours": metrics.get("actual_holding_hours") if metrics else None,
                    "is_justified_surrender": verdict.get("is_justified_surrender") if verdict else None,
                    "is_catastrophic_miss": verdict.get("is_catastrophic_miss") if verdict else None,
                },
            })
        except Exception:
            results.append({"filename": f.name, "error": "Failed to parse"})
    return {"sessions": results, "total": len(files)}


@router.get("/audits/{filename}")
def get_audit(filename: str, data_root: str = Query("")):
    """Return the full audit JSON for the given audit filename."""
    data_root = _resolve_data_root(data_root)
    filepath = (Path(data_root) / "audits" / filename).resolve()
    audits_dir = (Path(data_root) / "audits").resolve()
    if not str(filepath).startswith(str(audits_dir) + os.sep) and str(filepath) != str(audits_dir):
        raise HTTPException(status_code=404, detail="Not found")
    if not filepath.exists():
        return {"error": "Not found"}
    try:
        return json.loads(filepath.read_text())
    except Exception:
        return {"error": "Failed to parse"}


def run_audit_batch(data_root: str, progress_cb=None) -> dict:
    """Audit every un-audited session under ``{data_root}/sessions``.

    Extracted from the HTTP handler so the v2 API can run it in a background
    thread and report progress. ``progress_cb`` receives the running counters
    after each file.
    """
    log = logging.getLogger("AuditAPI")

    sessions_dir = Path(data_root) / "sessions"
    if not sessions_dir.exists():
        sessions_dir.mkdir(parents=True, exist_ok=True)

    session_files = sorted(
        [f for f in sessions_dir.glob("*.json")],
        key=lambda f: f.name,
    )

    counters = {"audited": 0, "skipped": 0, "waiting": 0, "empty": 0, "failed": 0}
    if not session_files:
        return {**counters, "done": 0, "total": 0}

    # Build AuditController (lightweight, one per batch)
    from src.utils.pipeline_utils import load_combined_config
    from src.analyzer.audit_controller import AuditController

    config = load_combined_config()
    controller = AuditController(config_dict=config, data_root=str(data_root), logger=log)

    log.info("Run-audit triggered: %d session files found in %s", len(session_files), sessions_dir)

    import threading

    counters_lock = threading.Lock()

    def _bump(key: str) -> None:
        with counters_lock:
            counters[key] += 1
            snapshot = {**counters, "total": len(session_files)}
        if progress_cb:
            progress_cb(snapshot)

    def _audit_one(session_path: Path) -> str:
        """Audit a single session file. Returns one of audited|skipped|waiting|empty|failed."""
        try:
            with open(session_path, "r", encoding="utf-8") as fh:
                session = json.load(fh)
            obs = session.get("observation", {})
            symbol = obs.get("symbol", "UNKNOWN")
            obs_ts = obs.get("observed_at")

            # Skip NEUTRAL sessions — no order to audit
            decision = session.get("final_decision", {})
            if decision.get("opinion", "").upper() == "NEUTRAL":
                _bump("skipped")
                return "skipped"

            from src.utils.datetime_utils import format_timestamp_for_filename
            ts_compact = format_timestamp_for_filename(obs_ts)

            if controller.is_already_audited(symbol, ts_compact):
                log.debug("Skipped (exists): %s", session_path.name)
                _bump("skipped")
                return "skipped"

            audit_bundle = controller.run_manual_audit(str(session_path), force=False)
            controller.save_report(audit_bundle)

            outcome = audit_bundle.get("market_outcome", {})
            result_str = outcome.get("tp_sl_result", "N/A")
            log.info("Audited: %s → %s", session_path.name, result_str)
            _bump("audited")
            return "audited"
        except Exception as e:
            msg = str(e)
            if "SESSION_MATURING" in msg:
                log.info("Waiting (maturing): %s — %s", session_path.name, msg)
                _bump("waiting")
                return "waiting"
            if "EMPTY_KLINES" in msg:
                log.info("Empty (no data): %s — %s", session_path.name, msg)
                _bump("empty")
                return "empty"
            log.exception("Audit failed: %s", session_path.name)
            _bump("failed")
            return "failed"

    # Run audits in parallel with ThreadPoolExecutor
    max_workers = min(4, len(session_files))
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        list(pool.map(_audit_one, session_files))

    done = counters["audited"] + counters["skipped"]
    log.info("Run-audit complete: done=%d waiting=%d empty=%d failed=%d total=%d",
             done, counters["waiting"], counters["empty"], counters["failed"], len(session_files))

    return {**counters, "done": done, "total": len(session_files)}


@router.post("/audits/run")
def run_audits(data_root: str = Query("")):
    """Trigger forensic audit against all un-audited sessions (legacy UI).

    Synchronous; the v2 dashboard uses /api/v2/audits/run instead.
    """
    return run_audit_batch(_resolve_data_root(data_root))


@router.get("/config")
def get_config():
    """Return UI-relevant config values (confidence threshold, quote currency, etc.)."""
    from src.utils.pipeline_utils import load_combined_config, get_project_version
    from src.utils.symbol_utils import get_quote_currency
    config = load_combined_config()
    threshold = int(config["binary_star"]["confidence_threshold"])
    risk_pt = config.get("trade_management", {}).get("risk_per_trade", 0.005)
    return {
        "confidence_threshold": threshold,
        "quote_currency": get_quote_currency(),
        "project_version": get_project_version(),
        "risk_per_trade": risk_pt,
    }

"""数据集视图（dashboard / 报告 / CLI 共用）：decision + read + audit → 行 / 交易 / 汇总。

- 每个 ts 取**最新** decision（按 created_at）；审计取当前 exit_policy/audit_version 的 audit。
- 状态：hold（无 order）| resolved（audit 已写）| open/pending（无 audit）。
- 不重算模拟；需要"open 还是 pending"时按需调用 stages.audit。
"""
from __future__ import annotations

from typing import Iterable, List, Optional

from src.pipeline.data import load_system_config
from src.store import artifacts, keys
from src.store.paths import trades_path


def _resolve(symbol: str, cfg: Optional[dict] = None) -> str:
    from src.stages.common import resolve
    return resolve(symbol, cfg)


def decision_rows(symbol: str, cfg: Optional[dict] = None) -> List[dict]:
    """该 symbol 每个 ts 的最新 decision + read + 当前版本的 audit（按 ts 升序）。"""
    from src.stages.audit import latest_decisions

    cfg = cfg or load_system_config()
    sym = _resolve(symbol, cfg)
    ep_hash = keys.exit_policy_hash(sym)
    decs = latest_decisions(artifacts.list_artifacts("decision", sym, cfg))
    rows: List[dict] = []
    for d in decs:
        ts = int(d.get("ts") or 0)
        read_art = artifacts.load_artifact("read", sym, ts, d.get("read_key") or "", cfg) or {}
        read = read_art.get("read") or {}
        chosen = d.get("chosen") or {}
        order = chosen.get("order") or {}
        akey = keys.audit_key(d.get("key") or "", ep_hash, keys.AUDIT_VERSION)
        audit = artifacts.load_artifact("audit", sym, ts, akey, cfg) or {}
        outcome = audit.get("outcome") or {}
        if not order:
            status = "hold"
        elif audit:
            status = "resolved"
        else:
            status = "open"
        rows.append({
            "key": d.get("key"), "ts": ts, "symbol": sym,
            "observed_at": keys.iso_of(ts),
            "read": read, "read_key": d.get("read_key"),
            "feature_key": d.get("feature_key"),
            "strategies": d.get("strategies") or {},
            "actions": d.get("actions") or [],
            "chosen": chosen or None,
            "direction": order.get("direction"),
            "entry": order.get("entry"), "tp": order.get("tp"), "sl": order.get("sl"),
            "rr": order.get("rr"),
            "strategy": chosen.get("strategy_id"),
            "reference_price": chosen.get("reference_price"),
            "audit_key": akey, "audit": audit or None,
            "result": outcome or None,
            "status": status,
            "exit_reason": (outcome or {}).get("exit_reason"),
            "pnl_r": (outcome or {}).get("pnl_r"),
        })
    return rows


def decision_detail(key: str, cfg: Optional[dict] = None) -> Optional[dict]:
    """按 decision key 找详情（跨 symbol）：read + actions + chosen + audit 结果。"""
    cfg = cfg or load_system_config()
    from src.pipeline.symbol_config import all_symbols

    for raw_sym in all_symbols():
        sym = _resolve(raw_sym, cfg)
        for d in artifacts.list_artifacts("decision", sym, cfg):
            if d.get("key") != key:
                continue
            ts = int(d.get("ts") or 0)
            read_art = artifacts.load_artifact("read", sym, ts, d.get("read_key") or "", cfg) or {}
            akey = keys.audit_key(d.get("key") or "", keys.exit_policy_hash(sym), keys.AUDIT_VERSION)
            audit = artifacts.load_artifact("audit", sym, ts, akey, cfg) or {}
            order = dict(((d.get("chosen") or {}).get("order")) or {})
            if order:
                entry, sl, tp = order.get("entry"), order.get("sl"), order.get("tp")
                if order.get("rr") is None and entry is not None and sl is not None and tp is not None:
                    risk = abs(float(entry) - float(sl))
                    order["rr"] = round(abs(float(tp) - float(entry)) / risk, 4) if risk > 0 else None
            return {
                "_run_id": key, "_symbol": sym,
                "source": "grid",
                "generated_at": keys.iso_of(ts),
                "ts": ts,
                "reference_price": (d.get("chosen") or {}).get("reference_price"),
                "read": read_art.get("read") or {},
                "read_key": d.get("read_key"),
                "feature_key": d.get("feature_key"),
                "strategies": d.get("strategies") or {},
                "actions": d.get("actions") or [],
                "chosen": {
                    "strategy_id": (d.get("chosen") or {}).get("strategy_id"),
                    "strategy_version": (d.get("chosen") or {}).get("strategy_version"),
                    "direction": order.get("direction"),
                    "order": order,
                    "result": (audit.get("outcome") or None),
                } if d.get("chosen") else None,
                "audit_key": akey,
                "audit": audit or None,
                "status": ("hold" if not d.get("chosen") else ("resolved" if audit else "open")),
            }
    return None


def trades_rows(symbols: Iterable[str], cfg: Optional[dict] = None,
                strategy: Optional[str] = None, source: str = "backtest",
                include_hold: bool = False) -> List[dict]:
    """逐笔交易（有 chosen 的 decision；resolved 带结果，open 无结果）。

    ``include_hold=True`` 时也返回 HOLD 决策（无 order；``tp_sl_result="HOLD"``）——
    供 Decision quality 图表画"全部决策"。
    """
    cfg = cfg or load_system_config()
    out: List[dict] = []
    for raw_sym in symbols:
        sym = _resolve(raw_sym, cfg)
        if source == "live":
            out.extend(live_trade_rows([sym], cfg, strategy))
            continue
        for r in decision_rows(sym, cfg):
            if not r.get("chosen"):
                if not include_hold:
                    continue
                if strategy and (r.get("strategy") or "") != strategy:
                    continue
                out.append({
                    "time": r["observed_at"], "symbol": sym, "strategy_id": None,
                    "key": r.get("key"), "rr": None, "opinion": "NEUTRAL",
                    "confidence": (r.get("read") or {}).get("macro_confidence"),
                    "is_filled": None, "tp_sl_result": "HOLD", "pnl_pct": None,
                    "bars_held": None, "status": "hold", "exit_reason": None,
                    "audit": None, "order": None,
                })
                continue
            if strategy and r.get("strategy") != strategy:
                continue
            res = r.get("result") or {}
            reason = str(res.get("exit_reason") or "").upper()
            if r["status"] == "resolved":
                tp_sl = ("TP_HIT" if reason == "TP" else "SL_HIT" if reason == "SL"
                         else "NO_FILL" if reason == "NO_FILL" else "NEITHER")
                is_filled = bool(res.get("filled"))
            else:
                tp_sl = "OPEN"
                is_filled = None
            out.append({
                "time": r["observed_at"], "symbol": sym,
                "strategy_id": r.get("strategy"), "key": r.get("key"),
                "rr": r.get("rr"),
                "opinion": "BULLISH" if r.get("direction") == "LONG" else "BEARISH",
                "confidence": (r.get("read") or {}).get("macro_confidence"),
                "is_filled": is_filled, "tp_sl_result": tp_sl,
                "pnl_pct": res.get("pnl_r"), "bars_held": res.get("bars_held"),
                "status": r["status"], "exit_reason": res.get("exit_reason"),
                "audit": r.get("audit") or None, "order": (r.get("chosen") or {}).get("order"),
            })
    out.sort(key=lambda x: x["time"])
    return out


def live_trade_rows(symbols: Iterable[str], cfg: Optional[dict] = None,
                    strategy: Optional[str] = None) -> List[dict]:
    """live 真实成交（live/trades.jsonl）。"""
    from src.store.io import read_jsonl

    out: List[dict] = []
    for raw_sym in symbols:
        sym = _resolve(raw_sym, cfg)
        for r in read_jsonl(trades_path(sym, cfg)):
            if strategy and r.get("strategy_id") != strategy:
                continue
            reason = str(r.get("exit_reason") or "").upper()
            tp_sl = "TP_HIT" if reason == "TP" else "SL_HIT" if reason == "SL" else "NO_FILL" if reason == "NO_FILL" else "NEITHER"
            out.append({
                "time": r.get("closed_at"), "symbol": sym,
                "strategy_id": r.get("strategy_id"), "key": r.get("decision_key"),
                "rr": (r.get("order") or {}).get("rr") if isinstance(r.get("order"), dict) else None,
                "opinion": "BULLISH" if r.get("direction") == "LONG" else "BEARISH",
                "confidence": None, "is_filled": True, "tp_sl_result": tp_sl,
                "pnl_pct": r.get("pnl_r"), "bars_held": r.get("bars_held"),
                "status": "resolved", "exit_reason": r.get("exit_reason"),
                "dry_run": bool(r.get("dry_run")),
            })
    out.sort(key=lambda x: str(x.get("time") or ""))
    return out


def performance_from(trades: List[dict], strategies: List[str], source: str = "backtest") -> dict:
    """KPI / equity（R 计）——与旧 Performance 页面口径一致。"""
    if not trades:
        return {
            "net_pnl_pct": 0.0, "win_rate": 0.0, "max_drawdown_pct": 0.0,
            "calmar_ratio": 0.0, "total_sessions": 0, "total_audited": 0,
            "total_filled": 0, "total_wins": 0, "total_losses": 0,
            "avg_confidence": 0.0, "equity_curve": [], "strategies": strategies,
            "unit": "R", "source": source,
        }
    filled = [t for t in trades if t["is_filled"] and t["pnl_pct"] is not None]
    wins = [t for t in filled if t["tp_sl_result"] == "TP_HIT"]
    losses = [t for t in filled if t["tp_sl_result"] == "SL_HIT"]
    win_rate = (len(wins) / len(filled) * 100) if filled else 0.0
    eq = peak = max_dd = 0.0
    curve = []
    for t in trades:
        if t["is_filled"] and t["pnl_pct"] is not None:
            eq += float(t["pnl_pct"])
        peak = max(peak, eq)
        max_dd = max(max_dd, peak - eq)
        curve.append({"time": t["time"], "cumulative_pnl_pct": round(eq, 3)})
    net = round(eq, 3)
    max_dd = round(max_dd, 3)
    return {
        "net_pnl_pct": net,
        "win_rate": round(win_rate, 1),
        "max_drawdown_pct": max_dd,
        "calmar_ratio": round(net / max_dd, 2) if max_dd > 0 else 0.0,
        "total_sessions": len(trades),
        "total_audited": len(trades),
        "total_filled": len(filled),
        "total_wins": len(wins),
        "total_losses": len(losses),
        "avg_confidence": 0.0,
        "equity_curve": curve,
        "strategies": strategies,
        "unit": "R",
        "source": source,
    }


def audit_pending(symbol: str, cfg: Optional[dict] = None) -> int:
    """有多少"有 order 且结果已定（resolved）但还没写 audit"的最新 decision。"""
    from src.stages.audit import audit_decision, latest_decisions

    cfg = cfg or load_system_config()
    sym = _resolve(symbol, cfg)
    ep_hash = keys.exit_policy_hash(sym)
    n = 0
    for d in latest_decisions(artifacts.list_artifacts("decision", sym, cfg)):
        if not d.get("chosen"):
            continue
        akey = keys.audit_key(d.get("key") or "", ep_hash, keys.AUDIT_VERSION)
        if artifacts.has_artifact("audit", sym, int(d["ts"]), akey, cfg):
            continue
        # 不落盘、不 fetch：只看本地已有 forward 是否能定结果
        try:
            res = audit_decision(sym, d, cfg, client=None, ensure=False, log=False)
            if res.get("status") == "resolved" and not artifacts.has_artifact("audit", sym, int(d["ts"]), akey, cfg):
                n += 1
        except Exception:  # noqa: BLE001
            continue
    return n


def live_state(symbol: str, cfg: Optional[dict] = None) -> dict:
    """live 运行态（live/loop_state.json）。"""
    from src.store.io import read_json
    from src.store.paths import loop_state_path

    cfg = cfg or load_system_config()
    return read_json(loop_state_path(_resolve(symbol, cfg), cfg), default={}) or {}

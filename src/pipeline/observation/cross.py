"""跨品种观测（Step1 同一 root 的多 symbol raw）：比值、滚动相关、beta、相对强弱、lead-lag。

Step1 已按 symbol 保存同网格 raw（klines/derived）；本模块只读 peer 的 window（不新增网络/raw 源）。
Step1 契约扩展：`system.yaml data.cross_assets` 声明对齐集合；observation key 纳入 peer klines hash。
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional

HOUR = 3_600_000


def _r(x, nd=4):
    if x is None:
        return None
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    return round(f, nd) if math.isfinite(f) else None


def _closes(bars) -> dict:
    out = {}
    for b in bars or []:
        try:
            t = int(b["open_time"] if isinstance(b, dict) else b.open_time)
            c = float(b["close"] if isinstance(b, dict) else b.close)
            if c > 0:
                out[t] = c
        except Exception:  # noqa: BLE001
            continue
    return out


def _aligned(a_bars, b_bars, interval_ms: int):
    """按 open_time 对齐的 (ts, self_close, peer_close) 升序列表。"""
    ma, mb = _closes(a_bars), _closes(b_bars)
    ts = sorted(set(ma) & set(mb))
    return [(t, ma[t], mb[t]) for t in ts]


def _log_returns(vals: List[float]) -> List[float]:
    return [math.log(vals[i] / vals[i - 1]) for i in range(1, len(vals)) if vals[i] > 0 and vals[i - 1] > 0]


def _corr(x: List[float], y: List[float]) -> Optional[float]:
    n = min(len(x), len(y))
    if n < 5:
        return None
    x = x[-n:]; y = y[-n:]
    mx = sum(x) / n; my = sum(y) / n
    vx = sum((a - mx) ** 2 for a in x); vy = sum((b - my) ** 2 for b in y)
    if vx <= 0 or vy <= 0:
        return None
    cov = sum((a - mx) * (b - my) for a, b in zip(x, y))
    return cov / math.sqrt(vx * vy)


def _beta(y: List[float], x: List[float]) -> Optional[float]:
    """self 对 peer 的 beta = cov(self, peer)/var(peer)。"""
    n = min(len(y), len(x))
    if n < 5:
        return None
    y = y[-n:]; x = x[-n:]
    mx = sum(x) / n; my = sum(y) / n
    vx = sum((a - mx) ** 2 for a in x)
    if vx <= 0:
        return None
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / vx


def _stats_at(bars_self, bars_peer, interval_ms: int, hours: float) -> dict:
    al = _aligned(bars_self, bars_peer, interval_ms)
    n = int(round(hours * HOUR / interval_ms))
    if len(al) < n + 1:
        return {"available": False, "reason": "insufficient_overlap", "bars_needed": n + 1, "bars": len(al)}
    sub = al[-(n + 1):]
    sc = [x[1] for x in sub]; pc = [x[2] for x in sub]
    sr = _log_returns(sc); pr = _log_returns(pc)
    corr = _corr(sr, pr); beta = _beta(sr, pr)
    ret_self = (sc[-1] / sc[0] - 1.0) * 100.0
    ret_peer = (pc[-1] / pc[0] - 1.0) * 100.0
    return {"available": True, "bars": n, "corr": _r(corr, 4), "beta": _r(beta, 4),
            "self_return_pct": _r(ret_self, 3), "peer_return_pct": _r(ret_peer, 3),
            "relative_strength_pct": _r(ret_self - ret_peer, 3)}


def _ratio_stats(bars_self, bars_peer, interval_ms: int, hours: float) -> dict:
    al = _aligned(bars_self, bars_peer, interval_ms)
    n = int(round(hours * HOUR / interval_ms))
    if len(al) < n + 1:
        return {"available": False, "reason": "insufficient_overlap", "bars_needed": n + 1, "bars": len(al)}
    sub = al[-(n + 1):]
    r0 = sub[0][1] / sub[0][2]; r1 = sub[-1][1] / sub[-1][2]
    return {"available": True, "change_pct": _r((r1 / r0 - 1.0) * 100.0, 3), "start": _r(r0, 6), "end": _r(r1, 6)}


def _lead_lag(bars_self, bars_peer, interval_ms: int, hours: float, max_lag: int) -> dict:
    """lag k>0 表示 peer 领先 self（用 peer[t-k] 与 self[t] 的收益相关）；k<0 表示 self 领先。"""
    al = _aligned(bars_self, bars_peer, interval_ms)
    n = int(round(hours * HOUR / interval_ms))
    if len(al) < n + max_lag + 2:
        return {"available": False, "reason": "insufficient_overlap"}
    sub = al[-(n + max_lag + 1):]
    sr = _log_returns([x[1] for x in sub]); pr = _log_returns([x[2] for x in sub])
    if len(sr) < max_lag + 6:
        return {"available": False, "reason": "insufficient_overlap"}
    best = None
    by_lag = {}
    for lag in range(-max_lag, max_lag + 1):
        if lag >= 0:
            x = pr[:len(pr) - lag]; y = sr[lag:]
        else:
            x = pr[-lag:]; y = sr[:len(sr) + lag]
        c = _corr(x, y)
        by_lag[str(lag)] = _r(c, 4)
        if c is not None and (best is None or abs(c) > abs(best[1])):
            best = (lag, c)
    return {"available": best is not None, "max_lag_bars": max_lag, "corr_by_lag": by_lag,
            "best_lag": best[0] if best else None, "best_corr": _r(best[1], 4) if best else None,
            "interpretation": ("peer_leads" if best and best[0] > 0 else ("self_leads" if best and best[0] < 0 else "synchronous")) if best else None}


def build_cross(self_symbol: str, self_window: dict, peer_windows: Dict[str, Optional[dict]],
                cfg: dict, sys_cfg: dict, ts: int) -> dict:
    ccfg = cfg.get("cross") or {}
    if not ccfg.get("enabled", True):
        return {"enabled": False, "assets": [], "available": False, "peers": []}
    micro_iv = str((sys_cfg.get("data", {}).get("timeframes", {}).get("micro", {}) or {}).get("interval", "15m"))
    macro_iv = str((sys_cfg.get("data", {}).get("timeframes", {}).get("macro", {}) or {}).get("interval", "1h"))
    from src.utils.datetime_utils import get_interval_seconds
    micro_ms = int(get_interval_seconds(micro_iv) * 1000); macro_ms = int(get_interval_seconds(macro_iv) * 1000)
    assets = [a for a in (ccfg.get("assets") or (sys_cfg.get("data") or {}).get("cross_assets") or []) if str(a).upper() != self_symbol.upper()]
    peers = []
    for peer in assets:
        peer = str(peer).upper()
        pw = (peer_windows or {}).get(peer)
        if not pw:
            peers.append({"symbol": peer, "available": False, "reason": "peer window unavailable"})
            continue
        sm, pm = self_window.get("micro") or [], pw.get("micro") or []
        sM, pM = self_window.get("macro") or [], pw.get("macro") or []
        al_m = _aligned(sm, pm, micro_ms)
        ratio = None; peer_price = None
        if al_m:
            _, sc, pc = al_m[-1]
            ratio = _r(sc / pc, 6); peer_price = _r(pc, 6)
        corr = {"micro": {}, "macro": {}}
        for h in ccfg.get("corr_hours_micro", [24, 48]):
            corr["micro"][f"{int(h)}h"] = _stats_at(sm, pm, micro_ms, float(h))
        for h in ccfg.get("corr_hours_macro", [24, 72, 168]):
            corr["macro"][f"{int(h)}h"] = _stats_at(sM, pM, macro_ms, float(h))
        beta = {}
        for h in ccfg.get("beta_hours", [24, 48, 72, 168]):
            if h <= max(ccfg.get("corr_hours_micro", [48])):
                beta[f"{int(h)}h"] = {"value": _stats_at(sm, pm, micro_ms, float(h)).get("beta"), "timeframe": "micro"}
            else:
                beta[f"{int(h)}h"] = {"value": _stats_at(sM, pM, macro_ms, float(h)).get("beta"), "timeframe": "macro"}
        ratio_change = {
            "24h": _ratio_stats(sm, pm, micro_ms, 24.0),
            "48h": _ratio_stats(sm, pm, micro_ms, 48.0),
            "72h": _ratio_stats(sM, pM, macro_ms, 72.0),
            "168h": _ratio_stats(sM, pM, macro_ms, 168.0),
        }
        # ratio percentile/z (macro 168h if available else micro available)
        ratio_hist = []
        for t, a, b in _aligned(sM, pM, macro_ms)[-168:]:
            if b > 0:
                ratio_hist.append(a / b)
        pct = z = None
        if ratio is not None and len(ratio_hist) >= 10:
            vals = ratio_hist + [ratio]
            pct = round(sum(1 for v in vals if v <= ratio) / len(vals) * 100.0, 1)
            mu = sum(vals) / len(vals); sd = math.sqrt(sum((v - mu) ** 2 for v in vals) / len(vals))
            z = round((ratio - mu) / sd, 3) if sd > 0 else None
        rel = {k: v.get("relative_strength_pct") for k, v in corr["micro"].items() if v.get("available")}
        rel.update({k: v.get("relative_strength_pct") for k, v in corr["macro"].items() if v.get("available")})
        c72 = ((corr["micro"].get("48h") or {}).get("corr"))
        cM = ((corr["macro"].get("72h") or {}).get("corr"))
        cm = c72 if c72 is not None else cM
        hi = float(ccfg.get("state_corr_high", 0.7)); mid = float(ccfg.get("state_corr_medium", 0.4))
        state = ("highly_correlated" if cm is not None and abs(cm) >= hi else
                 ("moderately_correlated" if cm is not None and abs(cm) >= mid else "uncorrelated_or_weak"))
        peers.append({
            "symbol": peer, "available": True, "peer_price": peer_price, "ratio": ratio,
            "ratio_change_pct": ratio_change, "ratio_percentile_168h": pct, "ratio_z_168h": z,
            "correlation": corr, "beta": beta, "relative_strength_pct": rel,
            "lead_lag": _lead_lag(sm, pm, micro_ms, 48.0, int(ccfg.get("leadlag_bars", 3))),
            "state": state,
        })
    return {"enabled": True, "self": self_symbol.upper(), "assets": assets, "peers": peers,
            "available": any(p.get("available") for p in peers),
            "definition": {"ratio": "self_close/peer_close", "corr": "pearson of log returns", "beta": "cov(self,peer)/var(peer)",
                           "lead_lag": "lag>0 => peer leads self", "relative_strength_pct": "self_return - peer_return"}}

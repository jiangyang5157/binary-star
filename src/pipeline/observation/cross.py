"""跨品种观测（Step1 同一 root 的多 symbol raw）：比值、滚动相关、beta、相对强弱、lead-lag。

Step1 已按 symbol 保存同网格 raw（klines/derived）；本模块只读 peer 的 window（不新增网络/raw 源）。
Step1 契约扩展：`system.yaml data.cross_assets` 声明对齐集合；observation key 纳入 peer klines hash。
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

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


def _contiguous_log_returns(aligned: list, interval_ms: int) -> tuple[List[float], List[float]]:
    """Compute log returns only across contiguous `interval_ms` bar steps (skipping missing-bar gaps)."""
    sr: List[float] = []
    pr: List[float] = []
    step = max(1, int(interval_ms))
    for i in range(1, len(aligned)):
        t0, s0, p0 = aligned[i - 1]
        t1, s1, p1 = aligned[i]
        if (t1 - t0) != step:
            continue
        if s0 > 0 and s1 > 0 and p0 > 0 and p1 > 0:
            sr.append(math.log(s1 / s0))
            pr.append(math.log(p1 / p0))
    return sr, pr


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


def _stats_from_aligned(al: list, interval_ms: int, hours: float) -> dict:
    n = int(round(hours * HOUR / interval_ms))
    if len(al) < n + 1:
        return {"available": False, "reason": "insufficient_overlap", "bars_needed": n + 1, "bars": len(al)}
    sub = al[-(n + 1):]
    sr, pr = _contiguous_log_returns(sub, interval_ms)
    corr = _corr(sr, pr); beta = _beta(sr, pr)
    ret_self = (sub[-1][1] / sub[0][1] - 1.0) * 100.0
    ret_peer = (sub[-1][2] / sub[0][2] - 1.0) * 100.0
    return {"available": True, "bars": n, "corr": _r(corr, 4), "beta": _r(beta, 4),
            "self_return_pct": _r(ret_self, 3), "peer_return_pct": _r(ret_peer, 3),
            "relative_strength_pct": _r(ret_self - ret_peer, 3)}


def _ratio_from_aligned(al: list, interval_ms: int, hours: float) -> dict:
    n = int(round(hours * HOUR / interval_ms))
    if len(al) < n + 1:
        return {"available": False, "reason": "insufficient_overlap", "bars_needed": n + 1, "bars": len(al)}
    sub = al[-(n + 1):]
    r0 = sub[0][1] / sub[0][2]; r1 = sub[-1][1] / sub[-1][2]
    return {"available": True, "change_pct": _r((r1 / r0 - 1.0) * 100.0, 3), "start": _r(r0, 6), "end": _r(r1, 6)}


def _lead_lag_from_aligned(al: list, interval_ms: int, hours: float, max_lag: int) -> dict:
    """lag k>0 表示 peer 领先 self（用 peer[t-k] 与 self[t] 的收益相关）；k<0 表示 self 领先。"""
    n = int(round(hours * HOUR / interval_ms))
    if len(al) < n + max_lag + 2:
        return {"available": False, "reason": "insufficient_overlap"}
    sub = al[-(n + max_lag + 1):]
    sr, pr = _contiguous_log_returns(sub, interval_ms)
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
        al_M = _aligned(sM, pM, macro_ms)
        ratio = None; peer_price = None; ratio_ts = None
        if al_m:
            ratio_ts, sc, pc = al_m[-1]
            ratio = _r(sc / pc, 6); peer_price = _r(pc, 6)
        corr: dict[str, dict[str, Any]] = {"micro": {}, "macro": {}}
        micro_hours = list(ccfg.get("corr_hours_micro") or [24, 48])
        macro_hours = list(ccfg.get("corr_hours_macro") or [24, 72, 168])
        for h in micro_hours:
            corr["micro"][f"{int(h)}h"] = _stats_from_aligned(al_m, micro_ms, float(h))
        for h in macro_hours:
            corr["macro"][f"{int(h)}h"] = _stats_from_aligned(al_M, macro_ms, float(h))
        max_micro_h = max(micro_hours) if micro_hours else 48
        beta = {}
        for h in ccfg.get("beta_hours", [24, 48, 72, 168]):
            hk = f"{int(h)}h"
            if h <= max_micro_h:
                st = corr["micro"].get(hk) or _stats_from_aligned(al_m, micro_ms, float(h))
                beta[hk] = {"value": st.get("beta"), "timeframe": "micro"}
            else:
                st = corr["macro"].get(hk) or _stats_from_aligned(al_M, macro_ms, float(h))
                beta[hk] = {"value": st.get("beta"), "timeframe": "macro"}
        ratio_change = {
            "24h": _ratio_from_aligned(al_m, micro_ms, 24.0),
            "48h": _ratio_from_aligned(al_m, micro_ms, 48.0),
            "72h": _ratio_from_aligned(al_M, macro_ms, 72.0),
            "168h": _ratio_from_aligned(al_M, macro_ms, 168.0),
        }
        # ratio percentile/z over 168h macro bars (profile-aware bar count, no double-count on boundary)
        n_168_macro = max(10, int(round(168.0 * HOUR / macro_ms)))
        al_M_168 = al_M[-n_168_macro:]
        ratio_hist = [a / b for _, a, b in al_M_168 if b > 0]
        last_macro_ts = al_M_168[-1][0] if al_M_168 else None
        pct = z = None
        if ratio is not None and len(ratio_hist) >= 10:
            # Compare bar CLOSE times (not open_times!) so :45 boundary bars are never double-counted
            same_close = (
                ratio_ts is not None
                and last_macro_ts is not None
                and (int(last_macro_ts) + macro_ms) == (int(ratio_ts) + micro_ms)
            )
            vals = ratio_hist if same_close else (ratio_hist + [ratio])
            pct = round(sum(1 for v in vals if v <= ratio) / len(vals) * 100.0, 1)
            mu = sum(vals) / len(vals); sd = math.sqrt(sum((v - mu) ** 2 for v in vals) / len(vals))
            z = round((ratio - mu) / sd, 3) if sd > 0 else None
        # Prefer micro relative strength when available; fill longer horizons from macro without clobbering
        rel = {k: v.get("relative_strength_pct") for k, v in corr["macro"].items() if v.get("available")}
        rel.update({k: v.get("relative_strength_pct") for k, v in corr["micro"].items() if v.get("available")})
        micro_pref = next((corr["micro"][f"{int(h)}h"].get("corr") for h in reversed(micro_hours) if (corr["micro"].get(f"{int(h)}h") or {}).get("corr") is not None), None)
        macro_pref = next((corr["macro"][f"{int(h)}h"].get("corr") for h in macro_hours if (corr["macro"].get(f"{int(h)}h") or {}).get("corr") is not None), None)
        cm = micro_pref if micro_pref is not None else macro_pref
        hi = float(ccfg.get("state_corr_high", 0.7)); mid = float(ccfg.get("state_corr_medium", 0.4))
        state = ("highly_correlated" if cm is not None and abs(cm) >= hi else
                 ("moderately_correlated" if cm is not None and abs(cm) >= mid else "uncorrelated_or_weak"))
        peers.append({
            "symbol": peer, "available": True, "peer_price": peer_price, "ratio": ratio,
            "ratio_change_pct": ratio_change, "ratio_percentile_168h": pct, "ratio_z_168h": z,
            "correlation": corr, "beta": beta, "relative_strength_pct": rel,
            "lead_lag": _lead_lag_from_aligned(al_m, micro_ms, 48.0, int(ccfg.get("leadlag_bars", 3))),
            "state": state,
        })
    return {"enabled": True, "self": self_symbol.upper(), "assets": assets, "peers": peers,
            "available": any(p.get("available") for p in peers),
            "definition": {"ratio": "self_close/peer_close", "corr": "pearson of log returns", "beta": "cov(self,peer)/var(peer)",
                           "lead_lag": "lag>0 => peer leads self", "relative_strength_pct": "self_return - peer_return"}}

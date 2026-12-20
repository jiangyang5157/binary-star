"""Old-main-style macro-VP research strategy (0-LLM; research only).

Terrain: macro VP computed from the active profile's macro bars (not a fixed 1h
interval; `vp_bars` defaults to profile.windows.macro_bars). Configurable VA
ratio, node detection and band/SL geometry. Signals are generated on the active
micro/decision grid; no 5m data is required.

Modes
-----
edge_fade:  price touches a value-area boundary band, then closes back inside;
            limit at the boundary band average (or far edge); SL at band far
            edge / average + ATR buffer; TP can be POC (full research TP),
            opposite VA edge, or RR.
flip_retest: break outside VAH/VAL, wait for a 15m retest/close back outside;
            optional market/limit entry; SL below/above the broken band; TP
            RR or next HVN/LVN/VA edge.
anchor:     old-main geometry: trend/fade bias; limit at nearest same-side
            POC / HVN / LVN anchor; TP nearest target above/below; SL entry -
           /+ structural_buffer_atr * macro ATR.

All strategy parameters are config keys (`params` or top-level). Nothing about
the timeframe is fixed: macro/micro intervals and windows come from profile.
"""
from __future__ import annotations

from bisect import bisect_left
from typing import Any, Dict, List, Optional

from src.pipeline.observation.vp import vp_snapshot
from src.store.history import load_klines


def _p(dec_cfg: dict) -> dict:
    return dec_cfg.get("params") if isinstance(dec_cfg.get("params"), dict) else dec_cfg


def _f(x, default=0.0) -> float:
    try:
        v = float(x)
        return v if v == v else default
    except (TypeError, ValueError):
        return default


def _atr(obs: dict, source: str) -> float:
    tf = obs["timeframes"]["macro" if source == "macro" else "micro"]
    return _f((tf.get("volatility") or {}).get("atr", {}).get("value"), 0.0)


def _vp_params(params: dict) -> dict:
    return {
        "value_area_ratio": float(params.get("va_ratio", 0.84)),
        "resolution_bins": int(params.get("resolution_bins", 300)),
        "atr_period": int(params.get("atr_period", 14)),
        "max_volume_node_count": int(params.get("max_node_count", 3)),
        "high_volume_node_detection_threshold": float(params.get("hvn_threshold", 0.15)),
        "low_volume_node_detection_threshold": float(params.get("lvn_threshold", 0.05)),
        "min_node_gap_atr": float(params.get("min_node_gap_atr", 1.2)),
    }


def _macro_snapshots(observations: List[dict], params: dict, context: Optional[dict]) -> List[Optional[dict]]:
    """Return one configurable macro VP snapshot per observation.

    Uses the last macro bar whose open_time < observation ts, so no future
    macro bar leaks into the decision. VP is recomputed from raw macro bars
    because the saved observation uses the production 68% VA; this research
    path supports configurable VA (84/86/etc).
    """
    if not context or not context.get("profile"):
        raise ValueError("main_vp requires the research_audit context/profile")
    prof = context["profile"]
    cfg = context["cfg"]
    macro_interval = prof["macro"]
    macro_bars = int(params.get("vp_bars") or prof["windows"]["macro_bars"])
    if macro_bars < 20:
        raise ValueError("vp_bars must be >= 20")
    bars = load_klines(context["symbol"], macro_interval, cfg)
    times = [int(b["open_time"]) for b in bars]
    vcfg = _vp_params(params)
    cache: Dict[int, dict] = {}
    out: List[Optional[dict]] = []
    for o in observations:
        ts = int(o["ts"])
        i = bisect_left(times, ts) - 1          # last macro bar with open_time < ts
        if i < macro_bars - 1:
            out.append(None); continue
        if i not in cache:
            window = bars[i + 1 - macro_bars:i + 1]
            snap = vp_snapshot(window, {"volume_profile": vcfg}, price=float(window[-1]["close"]))
            if not snap.get("available"):
                cache[i] = None
            else:
                cache[i] = {**snap, "_last_macro_open": int(window[-1]["open_time"])}
        out.append(cache[i])
    return out


def _decision(ts: int, branch: str, side: str, entry: float, sl: float, tp: float, *,
              order_type: str, limit_price: Optional[float], pending: int, risk_pct: float,
              meta: Optional[dict] = None) -> dict:
    oi = {"order_type": order_type, "entry": float(entry), "stop_loss": float(sl),
          "take_profit": float(tp), "risk_pct": float(risk_pct),
          "pending_timeout_min": int(pending)}
    if limit_price is not None:
        oi["limit_price"] = float(limit_price)
    rec = {"ts": int(ts), "branch": branch, "strategy": branch,
           "decision": {"action": "enter", "side": side, "order_intent": oi,
                        "reason_codes": [f"{branch}_{side}"]}}
    if meta:
        rec["meta"] = meta
    return rec


def _target_for_long(params: dict, entry: float, sl: float, vp: dict, atr: float, *, target_side: str = "long") -> Optional[float]:
    target = str(params.get("target", "poc"))
    early = float(params.get("tp_early_atr", 0.0)) * atr
    if target_side == "long":
        if target == "poc": tp = _f(vp.get("poc")) - early
        elif target == "opp": tp = _f(vp.get("vah")) - early
        elif target == "rr": tp = entry + float(params.get("rr", 2.0)) * (entry - sl)
        elif target == "next":
            cand = [_f(vp.get("vah"))] + [_f(x.get("price")) for x in (vp.get("hvn") or []) + (vp.get("lvn") or [])]
            cand = sorted(x for x in cand if x > entry + early)
            tp = (cand[0] - early) if cand else None
        else: raise ValueError(f"unknown target: {target}")
        return tp if (tp is not None and tp > entry) else None
    else:
        if target == "poc": tp = _f(vp.get("poc")) + early
        elif target == "opp": tp = _f(vp.get("val")) + early
        elif target == "rr": tp = entry - float(params.get("rr", 2.0)) * (sl - entry)
        elif target == "next":
            cand = [_f(vp.get("val"))] + [_f(x.get("price")) for x in (vp.get("hvn") or []) + (vp.get("lvn") or [])]
            cand = sorted((x for x in cand if 0 < x < entry - early), reverse=True)
            tp = (cand[0] + early) if cand else None
        else: raise ValueError(f"unknown target: {target}")
        return tp if (tp is not None and tp < entry) else None


def _rr_ok(entry: float, sl: float, tp: float, min_rr: float) -> bool:
    risk = abs(entry - sl); reward = abs(tp - entry)
    return risk > 0 and reward > 0 and reward / risk >= min_rr


def _edge_fade(obs: List[dict], snaps: List[Optional[dict]], params: dict, pending: int) -> List[dict]:
    out: List[dict] = []
    band = float(params.get("band_atr", 0.25))
    buf = float(params.get("buffer_atr", 0.75))
    max_dist = params.get("max_entry_distance_atr")
    min_rr = float(params.get("min_rr", 1.0))
    entry_at = str(params.get("entry_at", "band_avg"))
    sl_ref = str(params.get("sl_ref", "band_far"))
    atr_src = str(params.get("atr_source", "macro"))
    adx_max = params.get("adx_max"); adx_min = params.get("adx_min")
    require_inside = bool(params.get("require_inside", True))
    risk_pct = float(params.get("risk_pct", 0.5))
    for o, vp in zip(obs, snaps):
        if not vp:
            continue
        m = o["timeframes"]["micro"]; atr = _atr(o, atr_src)
        if atr <= 0: continue
        poc, vah, val = _f(vp.get("poc")), _f(vp.get("vah")), _f(vp.get("val"))
        if not (poc and vah and val and vah > val): continue
        adx = _f(((o["timeframes"].get("macro") or {}).get("trend") or {}).get("adx", {}).get("value"), 0.0)
        if adx_max is not None and adx > float(adx_max): continue
        if adx_min is not None and adx < float(adx_min): continue
        price = _f(m.get("price", {}).get("close")); high = _f(m.get("price", {}).get("high")); low = _f(m.get("price", {}).get("low"))
        if not (price and high and low): continue
        # band [center - band_atr*ATR, center + band_atr*ATR]
        half = band * atr
        long_touch = low <= val + half and price >= val and price <= vah
        short_touch = high >= vah - half and price <= vah and price >= val
        if require_inside and not (val <= price <= vah):
            continue
        if long_touch == short_touch:
            continue
        if long_touch:
            side = "long"
            if entry_at == "band_far": entry = val - half
            else: entry = val
            if sl_ref == "band_avg": sl = entry - buf * atr if entry_at != "band_avg" else val - buf * atr
            else: sl = val - half - buf * atr
            tp = _target_for_long(params, entry, sl, vp, atr, target_side="long")
        else:
            side = "short"
            if entry_at == "band_far": entry = vah + half
            else: entry = vah
            if sl_ref == "band_avg": sl = entry + buf * atr if entry_at != "band_avg" else vah + buf * atr
            else: sl = vah + half + buf * atr
            tp = _target_for_long(params, entry, sl, vp, atr, target_side="short")
        if tp is None or not _rr_ok(entry, sl, tp, min_rr): continue
        if max_dist is not None and abs(entry - price) / atr > float(max_dist): continue
        if abs(entry - sl) < float(params.get("min_sl_atr", 0.0)) * atr: continue
        out.append(_decision(o["ts"], "main_vp_edge_fade", side, entry, sl, tp,
                             order_type="limit", limit_price=entry, pending=pending,
                             risk_pct=risk_pct, meta={"target": params.get("target", "poc"),
                                                      "va_ratio": params.get("va_ratio"), "band_atr": band}))
    return out


def _flip_retest(obs: List[dict], snaps: List[Optional[dict]], params: dict, pending: int, prof: dict) -> List[dict]:
    out: List[dict] = []
    band = float(params.get("band_atr", 0.25)); buf = float(params.get("buffer_atr", 0.75))
    break_atr = float(params.get("break_atr", 0.25)); min_rr = float(params.get("min_rr", 1.0))
    atr_src = str(params.get("atr_source", "macro")); risk_pct = float(params.get("risk_pct", 0.5))
    entry_mode = str(params.get("retest_entry", "market"))
    max_wait_hours = float(params.get("retest_max_wait_hours", 8.0))
    max_wait = max(1, int(round(max_wait_hours * 60.0 / float(prof["micro_minutes"]))))
    max_dist = params.get("max_entry_distance_atr")
    state: Optional[dict] = None
    for i, (o, vp) in enumerate(zip(obs, snaps)):
        if not vp:
            state = None; continue
        m = o["timeframes"]["micro"]; atr = _atr(o, atr_src)
        if atr <= 0: state = None; continue
        poc, vah, val = _f(vp.get("poc")), _f(vp.get("vah")), _f(vp.get("val"))
        price = _f(m.get("price", {}).get("close")); low = _f(m.get("price", {}).get("low")); high = _f(m.get("price", {}).get("high"))
        if not (price and low and high and vah > val): continue
        half = band * atr
        if state is None:
            if price > vah + break_atr * atr:
                state = {"side": "long", "i": i, "level": vah}
            elif price < val - break_atr * atr:
                state = {"side": "short", "i": i, "level": val}
            continue
        if i - state["i"] > max_wait:
            state = None; continue
        side = state["side"]; level = state["level"]
        if side == "long":
            if price < level - half:      # fell back inside -> failed break
                state = None; continue
            retest = low <= level + half and price > level
            if not retest: continue
            entry = price if entry_mode == "market" else level
            sl = level - half - buf * atr
            tp = _target_for_long(params, entry, sl, vp, atr, target_side="long")
            if tp is None or not _rr_ok(entry, sl, tp, min_rr): state = None; continue
            if entry_mode == "limit" and max_dist is not None and abs(entry - price) / atr > float(max_dist): state = None; continue
            out.append(_decision(o["ts"], "main_vp_flip_retest", side, entry, sl, tp,
                                 order_type="market" if entry_mode == "market" else "limit",
                                 limit_price=None if entry_mode == "market" else level,
                                 pending=pending, risk_pct=risk_pct,
                                 meta={"break_level": level, "break_i": state["i"], "retest_i": i,
                                       "va_ratio": params.get("va_ratio")}))
            state = None
        else:
            if price > level + half:
                state = None; continue
            retest = high >= level - half and price < level
            if not retest: continue
            entry = price if entry_mode == "market" else level
            sl = level + half + buf * atr
            tp = _target_for_long(params, entry, sl, vp, atr, target_side="short")
            if tp is None or not _rr_ok(entry, sl, tp, min_rr): state = None; continue
            if entry_mode == "limit" and max_dist is not None and abs(entry - price) / atr > float(max_dist): state = None; continue
            out.append(_decision(o["ts"], "main_vp_flip_retest", side, entry, sl, tp,
                                 order_type="market" if entry_mode == "market" else "limit",
                                 limit_price=None if entry_mode == "market" else level,
                                 pending=pending, risk_pct=risk_pct,
                                 meta={"break_level": level, "break_i": state["i"], "retest_i": i,
                                       "va_ratio": params.get("va_ratio")}))
            state = None
    return out


def _anchor(obs: List[dict], snaps: List[Optional[dict]], params: dict, pending: int) -> List[dict]:
    """Old-main geometry: nearest same-side POC/HVN/LVN limit anchor; TP nearest target."""
    out: List[dict] = []
    buf = float(params.get("buffer_atr", 0.75)); min_rr = float(params.get("min_rr", 1.0))
    atr_src = str(params.get("atr_source", "macro")); risk_pct = float(params.get("risk_pct", 0.5))
    bias = str(params.get("bias", "trend"))
    adx_min = float(params.get("adx_min", 20.0)); adx_max = params.get("adx_max")
    max_dist = params.get("max_entry_distance_atr", 1.2)
    for o, vp in zip(obs, snaps):
        if not vp: continue
        m = o["timeframes"]["micro"]; atr = _atr(o, atr_src)
        if atr <= 0: continue
        poc, vah, val = _f(vp.get("poc")), _f(vp.get("vah")), _f(vp.get("val"))
        price = _f(m.get("price", {}).get("close"))
        if not (poc and vah and val and price and vah > val): continue
        macro = o["timeframes"].get("macro") or {}
        adx_obj = (macro.get("trend") or {}).get("adx") or {}
        adx = _f(adx_obj.get("value")); adx_dir = str(adx_obj.get("direction") or "")
        if bias == "trend":
            if adx < adx_min or adx_dir not in ("bull", "bear"): continue
            side = "long" if adx_dir == "bull" else "short"
        else:  # fade bias: below POC -> long, above POC -> short
            if price < poc: side = "long"
            elif price > poc: side = "short"
            else: continue
        nodes = [_f(x.get("price")) for x in (vp.get("hvn") or []) + (vp.get("lvn") or [])]
        if side == "long":
            cand = ([poc] if poc < price else []) + [x for x in nodes if 0 < x < price]
            if not cand: continue
            entry = max(cand)
            sl = entry - buf * atr
            targets = sorted([vah] + [x for x in nodes if x > price])
            tp = targets[0] if targets else None
        else:
            cand = ([poc] if poc > price else []) + [x for x in nodes if x > price]
            if not cand: continue
            entry = min(cand)
            sl = entry + buf * atr
            targets = sorted(([val] + [x for x in nodes if 0 < x < price]), reverse=True)
            tp = targets[0] if targets else None
        if tp is None or not _rr_ok(entry, sl, tp, min_rr): continue
        if abs(entry - price) / atr > float(max_dist): continue
        out.append(_decision(o["ts"], "main_vp_anchor", side, entry, sl, tp,
                             order_type="limit", limit_price=entry, pending=pending,
                             risk_pct=risk_pct, meta={"bias": bias, "adx": adx}))
    return out


def main_vp(observations: List[dict], dec_cfg: dict, cost: dict, pending: int,
            context: Optional[dict] = None) -> List[dict]:
    params = _p(dec_cfg); mode = str(params.get("mode", "edge_fade"))
    snaps = _macro_snapshots(observations, params, context)
    if mode == "edge_fade":
        return _edge_fade(observations, snaps, params, pending)
    if mode == "flip_retest":
        return _flip_retest(observations, snaps, params, pending, context["profile"])
    if mode == "anchor":
        return _anchor(observations, snaps, params, pending)
    raise ValueError(f"unknown main_vp mode: {mode}")

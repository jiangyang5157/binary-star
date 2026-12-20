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
    accept_bars = int(params.get("accept_bars", 1))
    break_volume_min = params.get("break_volume_min")
    trend_strength_min = params.get("trend_strength_min")
    require_macro_strong = bool(params.get("require_macro_strong", False))
    allow_side = str(params.get("allow_side", "both"))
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
            tf = str(params.get("trend_filter", "none"))
            macro = o["timeframes"].get("macro") or {}
            alignment = str(((macro.get("trend") or {}).get("alignment")) or "")
            flags = ((o.get("regime") or {}).get("flags") or {})
            allow_long = (tf == "none" or (tf == "ema_stack" and alignment == "bullish_stack") or (tf == "flags" and bool(flags.get("macro_trend_up"))) or (tf == "flags+ema" and bool(flags.get("macro_trend_up")) and alignment == "bullish_stack")) and allow_side in ("both", "long")
            allow_short = (tf == "none" or (tf == "ema_stack" and alignment == "bearish_stack") or (tf == "flags" and bool(flags.get("macro_trend_down"))) or (tf == "flags+ema" and bool(flags.get("macro_trend_down")) and alignment == "bearish_stack")) and allow_side in ("both", "short")
            micro_vol = float((((m.get("volume") or {}).get("volume") or {}).get("ratio_vs_ma")) or 0.0)
            adx = _f(((macro.get("trend") or {}).get("adx") or {}).get("value"), 0.0)
            ok_strength = (not require_macro_strong or bool(flags.get("macro_trend_strong"))) and \
                          (trend_strength_min is None or adx >= float(trend_strength_min))
            ok_vol = break_volume_min is None or micro_vol >= float(break_volume_min)
            if price > vah + break_atr * atr and allow_long and ok_strength and ok_vol:
                state = {"side": "long", "i": i, "level": vah, "outside": 1}
            elif price < val - break_atr * atr and allow_short and ok_strength and ok_vol:
                state = {"side": "short", "i": i, "level": val, "outside": 1}
            continue
        if i - state["i"] > max_wait:
            state = None; continue
        side = state["side"]; level = state["level"]
        if side == "long":
            if price < level - half:      # fell back inside -> failed break
                state = None; continue
            retest = low <= level + half and price > level
            if retest and state.get("outside", 0) >= accept_bars:
                if _aux_filters(o, "long", params):
                    entry = price if entry_mode == "market" else level
                    sl = level - half - buf * atr
                    tp = _target_for_long(params, entry, sl, vp, atr, target_side="long")
                    if tp is not None and _rr_ok(entry, sl, tp, min_rr) and not (entry_mode == "limit" and max_dist is not None and abs(entry - price) / atr > float(max_dist)):
                        out.append(_decision(o["ts"], "main_vp_flip_retest", side, entry, sl, tp,
                                             order_type="market" if entry_mode == "market" else "limit",
                                             limit_price=None if entry_mode == "market" else level,
                                             pending=pending, risk_pct=risk_pct,
                                             meta={"break_level": level, "break_i": state["i"], "retest_i": i,
                                                   "va_ratio": params.get("va_ratio"), "accept_bars": accept_bars}))
                    state = None
                else:
                    state = None
                continue
            if price > level:
                state["outside"] = state.get("outside", 0) + 1
            continue
        else:
            if price > level + half:
                state = None; continue
            retest = high >= level - half and price < level
            if retest and state.get("outside", 0) >= accept_bars:
                if _aux_filters(o, "short", params):
                    entry = price if entry_mode == "market" else level
                    sl = level + half + buf * atr
                    tp = _target_for_long(params, entry, sl, vp, atr, target_side="short")
                    if tp is not None and _rr_ok(entry, sl, tp, min_rr) and not (entry_mode == "limit" and max_dist is not None and abs(entry - price) / atr > float(max_dist)):
                        out.append(_decision(o["ts"], "main_vp_flip_retest", side, entry, sl, tp,
                                             order_type="market" if entry_mode == "market" else "limit",
                                             limit_price=None if entry_mode == "market" else level,
                                             pending=pending, risk_pct=risk_pct,
                                             meta={"break_level": level, "break_i": state["i"], "retest_i": i,
                                                   "va_ratio": params.get("va_ratio"), "accept_bars": accept_bars}))
                    state = None
                else:
                    state = None
                continue
            if price < level:
                state["outside"] = state.get("outside", 0) + 1
            continue
    return out


def _target_context(side: str, entry: float, sl: float, vp: dict, atr: float, params: dict) -> Optional[float]:
    """Target for the conditional 1h-structure / 15m-confirmation mode.

    opp: opposite 1h VA edge; poc: 1h POC; next_hvn: next 1h HVN (fallback VA edge); rr.
    """
    target = str(params.get("target", "opp"))
    early = float(params.get("tp_early_atr", 0.0)) * atr
    if side == "long":
        if target == "poc": tp = _f(vp.get("poc")) - early
        elif target == "opp": tp = _f(vp.get("vah")) - early
        elif target == "rr": tp = entry + float(params.get("rr", 2.0)) * (entry - sl)
        elif target == "next_hvn":
            cand = sorted(_f(x.get("price")) for x in (vp.get("hvn") or []) if _f(x.get("price")) > entry + early)
            tp = (cand[0] - early) if cand else (_f(vp.get("vah")) - early)
        else: raise ValueError(f"unknown target: {target}")
        return tp if tp is not None and tp > entry else None
    if target == "poc": tp = _f(vp.get("poc")) + early
    elif target == "opp": tp = _f(vp.get("val")) + early
    elif target == "rr": tp = entry - float(params.get("rr", 2.0)) * (sl - entry)
    elif target == "next_hvn":
        cand = sorted((_f(x.get("price")) for x in (vp.get("hvn") or []) if 0 < _f(x.get("price")) < entry - early), reverse=True)
        tp = (cand[0] + early) if cand else (_f(vp.get("val")) + early)
    else: raise ValueError(f"unknown target: {target}")
    return tp if tp is not None and tp < entry else None


def _aux_filters(o: dict, side: str, params: dict) -> bool:
    """Optional micro auxiliary confirmations (EMA/RSI/volume/CVD); all config-driven."""
    m = o["timeframes"]["micro"]
    if params.get("require_micro_ema"):
        tr = m.get("trend") or {}; ema = tr.get("ema") or {}
        price = _f((m.get("price") or {}).get("close"))
        slow = _f((ema.get("55") or {}).get("value")); longv = _f((ema.get("200") or {}).get("value"))
        if side == "long" and not (price > slow and price > longv): return False
        if side == "short" and not (price < slow and price < longv): return False
    rsi_raw = ((m.get("momentum") or {}).get("rsi") or {}).get("14", {})
    rsi = _f(rsi_raw.get("value"), 0.0) if isinstance(rsi_raw, dict) else _f(rsi_raw, 0.0)
    if side == "long" and params.get("rsi_long_max") is not None and not (rsi < float(params["rsi_long_max"])): return False
    if side == "short" and params.get("rsi_short_min") is not None and not (rsi > float(params["rsi_short_min"])): return False
    vol = float((((m.get("volume") or {}).get("volume") or {}).get("ratio_vs_ma")) or 0.0)
    if params.get("volume_min") is not None and vol < float(params["volume_min"]): return False
    if params.get("volume_max") is not None and vol > float(params["volume_max"]): return False
    cvd = str((((m.get("volume") or {}).get("cvd") or {}).get("state")) or "")
    allowed_cvd = params.get("cvd_states")
    if allowed_cvd is not None and cvd not in [str(x) for x in allowed_cvd]:
        return False
    mode = str(params.get("cvd_filter") or "")
    if mode == "not_neutral":
        if cvd == "neutral": return False
    if mode == "not_opposite":
        if side == "long" and cvd == "bear": return False
        if side == "short" and cvd == "bull": return False
    elif mode == "confirm":
        if side == "long" and cvd != "bull": return False
        if side == "short" and cvd != "bear": return False
    return True


def _context(obs: List[dict], snaps: List[Optional[dict]], params: dict, pending: int) -> List[dict]:
    """Conditional 1h POC/HVN/LVN/swing band rejection with 15m close confirmation.

    Trades only:
    - 1h RANGE: rejection at a support band -> long; at a resistance band -> short.
    - 1h TREND pullback: rejection at a support band in an uptrend -> long;
      rejection at a resistance band in a downtrend -> short; never counter-trend fade.
    No trade for ambiguous/transition regimes, or when the 15m bar only "touches"
    without closing back on the rejection side.

    SL = band far edge + buffer_atr * macro ATR; entry = market next 15m open after
    the confirmation close. TP = 1h opposite VA / POC / next HVN / RR (config).
    """
    out: List[dict] = []
    half_atr = float(params.get("band_atr", 0.5))
    buf = float(params.get("buffer_atr", 2.0))
    wick_atr = float(params.get("reject_wick_atr", 0.2))
    body_dir = bool(params.get("require_body_dir", True))
    min_rr = float(params.get("min_rr", 1.0))
    entry_mode = str(params.get("entry_mode", "market"))
    allow_range = bool(params.get("allow_range", True))
    allow_trend = bool(params.get("allow_trend", True))
    range_inside = bool(params.get("range_require_inside_va", True))
    types = [str(x) for x in (params.get("level_types") or ["poc", "hvn", "lvn", "swing"])]
    risk_pct = float(params.get("risk_pct", 0.5))
    atr_src = str(params.get("atr_source", "macro"))
    micro_atr_src = str(params.get("wick_atr_source", "micro"))
    for o, vp in zip(obs, snaps):
        if not vp: continue
        m = o["timeframes"]["micro"]; atr = _atr(o, atr_src); matr = _atr(o, micro_atr_src)
        if atr <= 0 or matr <= 0:
            continue
        poc, vah, val = _f(vp.get("poc")), _f(vp.get("vah")), _f(vp.get("val"))
        price = _f(m.get("price", {}).get("close")); op = _f(m.get("price", {}).get("open"))
        high = _f(m.get("price", {}).get("high")); low = _f(m.get("price", {}).get("low"))
        if not (poc and vah and val and price and op and high and low and vah > val):
            continue
        flags = ((o.get("regime") or {}).get("flags") or {})
        alignment = str((((o["timeframes"].get("macro") or {}).get("trend") or {}).get("alignment")) or "")
        trend_source = str(params.get("trend_source", "flags"))
        flag_range = bool(flags.get("macro_trend_range"))
        flag_up = bool(flags.get("macro_trend_up")); flag_down = bool(flags.get("macro_trend_down"))
        ema_up = alignment == "bullish_stack"; ema_down = alignment == "bearish_stack"
        if trend_source == "ema_stack":
            is_up = ema_up; is_down = ema_down
            is_range = flag_range and not (ema_up or ema_down)
        elif trend_source == "flags+ema":
            is_up = flag_up and ema_up; is_down = flag_down and ema_down
            is_range = flag_range and not (ema_up or ema_down)
        else:
            is_range = flag_range; is_up = flag_up; is_down = flag_down
        if is_range and not allow_range:
            continue
        if (is_up or is_down) and not allow_trend:
            continue
        if not (is_range or is_up or is_down):
            continue
        if is_range and range_inside and not (val <= price <= vah):
            continue
        # Build 1h structure levels (POC / HVN / LVN / swing highs & lows).
        levels: List[tuple[float, str]] = []
        if "poc" in types:
            levels.append((poc, "poc"))
        for kind, key in (("hvn", "hvn"), ("lvn", "lvn")):
            if kind in types:
                levels += [(_f(x.get("price")), kind) for x in (vp.get(key) or []) if _f(x.get("price")) > 0]
        if "swing" in types:
            sw = ((o["timeframes"].get("macro") or {}).get("trend") or {}).get("swings") or {}
            levels += [(_f(x.get("price")), "swing_high") for x in (sw.get("highs") or []) if _f(x.get("price")) > 0]
            levels += [(_f(x.get("price")), "swing_low") for x in (sw.get("lows") or []) if _f(x.get("price")) > 0]
        # Dedup near-identical prices (keep first kind).
        uniq: List[tuple[float, str]] = []
        for px, kind in sorted(levels, key=lambda x: x[0]):
            if not uniq or abs(px - uniq[-1][0]) > 0.1 * atr:
                uniq.append((px, kind))
        half = half_atr * atr
        body = price - op
        # Rejection long: low enters support band, close back ABOVE band, bullish body,
        # lower wick >= wick_atr * micro ATR. Short mirror.
        long_ok = (body > 0 if body_dir else True) and (min(op, price) - low) >= wick_atr * matr
        short_ok = (body < 0 if body_dir else True) and (high - max(op, price)) >= wick_atr * matr
        chosen = None
        if long_ok and (is_range or is_up):
            cands = [(lvl, kind) for lvl, kind in uniq
                     if lvl <= price - half and low <= lvl + half and price >= lvl + half]
            if cands:
                chosen = ("long", max(cands, key=lambda x: x[0]))
        if chosen is None and short_ok and (is_range or is_down):
            cands = [(lvl, kind) for lvl, kind in uniq
                     if lvl >= price + half and high >= lvl - half and price <= lvl - half]
            if cands:
                chosen = ("short", min(cands, key=lambda x: x[0]))
        if chosen is None:
            continue
        side, (lvl, kind) = chosen
        if not _aux_filters(o, side, params):
            continue
        if side == "long":
            sl = lvl - half - buf * atr
            tp = _target_context("long", price, sl, vp, atr, params)
        else:
            sl = lvl + half + buf * atr
            tp = _target_context("short", price, sl, vp, atr, params)
        if tp is None or not _rr_ok(price, sl, tp, min_rr):
            continue
        if entry_mode == "market":
            out.append(_decision(o["ts"], "main_vp_context", side, price, sl, tp,
                                 order_type="market", limit_price=None, pending=pending,
                                 risk_pct=risk_pct,
                                 meta={"regime": "range" if is_range else ("trend_up" if is_up else "trend_down"),
                                       "level": lvl, "level_kind": kind, "band_atr": half_atr,
                                       "buffer_atr": buf}))
        else:
            entry = lvl
            if abs(entry - price) / atr > float(params.get("max_entry_distance_atr", 1.0)): continue
            if not _rr_ok(entry, sl, tp, min_rr): continue
            out.append(_decision(o["ts"], "main_vp_context", side, entry, sl, tp,
                                 order_type="limit", limit_price=entry, pending=pending,
                                 risk_pct=risk_pct,
                                 meta={"regime": "range" if is_range else ("trend_up" if is_up else "trend_down"),
                                       "level": lvl, "level_kind": kind, "band_atr": half_atr,
                                       "buffer_atr": buf}))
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


def _vah_reject(obs: List[dict], snaps: List[Optional[dict]], params: dict, pending: int) -> List[dict]:
    """XAUT-specific research mode: 15m rejection at macro VP VAH, short only,
    in 1h UP or RANGE (never in 1h DOWN). Market next-open entry.

    Event study on XAUT: VAH rejection in UP/RANGE had positive short forward
    returns at 8-32 bars; in DOWN it failed. Entry = close after rejection
    (market next open); SL = VAH + band + buffer; TP = POC/VAL/RR.
    """
    out: List[dict] = []
    band = float(params.get("band_atr", 0.25)); buf = float(params.get("buffer_atr", 1.5))
    min_rr = float(params.get("min_rr", 1.0)); wick_atr = float(params.get("reject_wick_atr", 0.2))
    require_body = bool(params.get("require_bear_body", True))
    allow_up = bool(params.get("allow_up", True)); allow_range = bool(params.get("allow_range", True))
    require_inside = bool(params.get("require_inside_va", True))
    atr_src = str(params.get("atr_source", "macro")); wick_src = str(params.get("wick_atr_source", "micro"))
    risk_pct = float(params.get("risk_pct", 0.5)); target = str(params.get("target", "poc"))
    early = float(params.get("tp_early_atr", 0.0))
    for o, vp in zip(obs, snaps):
        if not vp: continue
        m = o["timeframes"]["micro"]; atr = _atr(o, atr_src); matr = _atr(o, wick_src)
        if atr <= 0 or matr <= 0: continue
        poc, vah, val = _f(vp.get("poc")), _f(vp.get("vah")), _f(vp.get("val"))
        price = _f(m.get("price", {}).get("close")); op = _f(m.get("price", {}).get("open"))
        high = _f(m.get("price", {}).get("high")); low = _f(m.get("price", {}).get("low"))
        if not (poc and vah and val and price and op and high and low and vah > val): continue
        fl = ((o.get("regime") or {}).get("flags") or {})
        is_up = bool(fl.get("macro_trend_up")); is_range = bool(fl.get("macro_trend_range"))
        if not ((is_up and allow_up) or (is_range and allow_range)): continue
        if require_inside and not (val <= price <= vah): continue
        half = band * atr
        touch = high >= vah - half and price <= vah
        if not touch: continue
        body = price - op
        if require_body and not (body < 0): continue
        upper_wick = high - max(op, price)
        if upper_wick < wick_atr * matr: continue
        # target
        if target == "poc": tp = poc - early * atr
        elif target == "val": tp = val - early * atr
        elif target == "rr": tp = price - float(params.get("rr", 2.0)) * ((vah + half + buf * atr) - price)
        elif target == "next":
            cand = [_f(vp.get("val"))] + [_f(x.get("price")) for x in (vp.get("hvn") or []) + (vp.get("lvn") or [])]
            cand = sorted((x for x in cand if 0 < x < price - early * atr), reverse=True)
            tp = (cand[0] + early * atr) if cand else None
        else: raise ValueError(f"unknown target: {target}")
        sl = vah + half + buf * atr
        if tp is None or tp >= price: continue
        if not _rr_ok(price, sl, tp, min_rr): continue
        out.append(_decision(o["ts"], "main_vp_vah_reject", "short", price, sl, tp,
                             order_type="market", limit_price=None, pending=pending,
                             risk_pct=risk_pct,
                             meta={"regime": "up" if is_up else "range", "vah": vah,
                                   "band_atr": band, "buffer_atr": buf, "target": target}))
    return out


def _regime_break(obs: List[dict], snaps: List[Optional[dict]], params: dict, pending: int) -> List[dict]:
    """XAUT-specific research: breakdown/breakout of macro VP boundary in a chosen
    1h regime, based on XAUT event-study findings.

    - direction=short, level=val, regime=up: VAL breakdown short in 1h UP
    - direction=long,  level=vah, regime=down: VAH breakout long in 1h DOWN
    Market next open; SL = level +/- (band+buffer)*ATR; TP = POC / RR / next; optional
    micro CVD/volume confirmation via _aux_filters.
    """
    out: List[dict] = []
    direction = str(params.get("direction", "short")); regime = str(params.get("regime", "up"))
    level_name = str(params.get("level", "val"))
    break_atr = float(params.get("break_atr", 0.25)); band = float(params.get("band_atr", 1.0))
    buf = float(params.get("buffer_atr", 1.5)); min_rr = float(params.get("min_rr", 1.0))
    atr_src = str(params.get("atr_source", "macro")); risk_pct = float(params.get("risk_pct", 0.5))
    target = str(params.get("target", "poc")); early = float(params.get("tp_early_atr", 0.0))
    require_dir_body = bool(params.get("require_dir_body", False))
    for o, vp in zip(obs, snaps):
        if not vp: continue
        m = o["timeframes"]["micro"]; atr = _atr(o, atr_src)
        if atr <= 0: continue
        poc, vah, val = _f(vp.get("poc")), _f(vp.get("vah")), _f(vp.get("val"))
        price = _f(m.get("price", {}).get("close")); op = _f(m.get("price", {}).get("open"))
        if not (poc and vah and val and price and op and vah > val): continue
        fl = ((o.get("regime") or {}).get("flags") or {})
        reg_ok = (regime == "up" and bool(fl.get("macro_trend_up"))) or \
                 (regime == "down" and bool(fl.get("macro_trend_down"))) or \
                 (regime == "range" and bool(fl.get("macro_trend_range")))
        if not reg_ok: continue
        level = val if level_name == "val" else vah
        if direction == "short":
            if not (price < level - break_atr * atr): continue
            if require_dir_body and not (price < op): continue
            sl = level + band * atr + buf * atr
        else:
            if not (price > level + break_atr * atr): continue
            if require_dir_body and not (price > op): continue
            sl = level - band * atr - buf * atr
        tp = _target_for_long(params, price, sl, vp, atr, target_side=direction)
        if tp is None or not _rr_ok(price, sl, tp, min_rr): continue
        if not _aux_filters(o, direction, params): continue
        out.append(_decision(o["ts"], "main_vp_regime_break", direction, price, sl, tp,
                             order_type="market", limit_price=None, pending=pending,
                             risk_pct=risk_pct,
                             meta={"regime": regime, "level": level_name, "break_atr": break_atr,
                                   "band_atr": band, "buffer_atr": buf, "target": target}))
    return out


def _ema_vp(obs: List[dict], snaps: List[Optional[dict]], params: dict, pending: int,
            cost: dict, context: Optional[dict]) -> List[dict]:
    """XAUT hybrid: existing macro-EMA trend candidate + VP structure filter/override.

    VP is the reference structure; the EMA candidate provides direction/timing.
    Configurable: poc_side (above/below), poc_tol_atr, cvd_states/volume_min,
    tp_mode (poc/val/vah/rr), sl_mode (vp/atr), etc.
    """
    from pathlib import Path
    from src.pipeline.strategy_decision import builder as _sb
    from src.pipeline.strategy_decision.config import load_decision_config
    root = Path(__file__).resolve().parents[3]
    bp = params.get("base_flat") or "research/step4/base/strategy_decision.ema_macro_trend_xaut_v1.yaml"
    base_cfg = load_decision_config(path=str((root / bp).resolve()))
    out: List[dict] = []
    poc_side = str(params.get("poc_side", "any"))
    tol = float(params.get("poc_tol_atr", 0.0)); band = float(params.get("band_atr", 0.25)); buf = float(params.get("buffer_atr", 1.5))
    for o, vp in zip(obs, snaps):
        r = _sb.decide(o, base_cfg, cost, pending, read_mode="none")
        dec0 = r.get("decision") or {}
        if str(dec0.get("action") or "") != "enter":
            continue
        if not vp:
            continue
        m = o["timeframes"]["micro"]; price = _f((m.get("price") or {}).get("close")); atr = _atr(o, "macro")
        if not (price and atr > 0):
            continue
        poc, vah, val = _f(vp.get("poc")), _f(vp.get("vah")), _f(vp.get("val"))
        if not (poc and vah and val):
            continue
        side = str(dec0.get("side") or "")
        cvd_state = str((((m.get("volume") or {}).get("cvd") or {}).get("state")) or "")
        union_cvd = bool(params.get("poc_or_cvd_bull", False))
        if side == "short":
            if poc_side == "above":
                ok = (price >= poc - tol * atr) or (union_cvd and cvd_state == "bull")
                if not ok: continue
            if poc_side == "below" and not (price <= poc + tol * atr): continue
        else:
            if poc_side == "above":
                ok = (price <= poc + tol * atr) or (union_cvd and cvd_state == "bear")
                if not ok: continue
            if poc_side == "below" and not (price >= poc - tol * atr): continue
        if not _aux_filters(o, side, params):
            continue
        dec = dict(dec0); oi = dict(dec.get("order_intent") or {})
        entry = _f(oi.get("entry"), price); sl = _f(oi.get("stop_loss")); tp = _f(oi.get("take_profit"))
        if params.get("sl_mode") == "vp":
            sl = (vah + band * atr + buf * atr) if side == "short" else (val - band * atr - buf * atr)
            oi["stop_loss"] = float(sl)
        tmode = str(params.get("tp_mode") or "")
        if tmode:
            tp2 = _target_for_long({"target": tmode, "rr": params.get("rr", 2.0), "tp_early_atr": params.get("tp_early_atr", 0.0)},
                                   entry, sl, vp, atr, target_side=side)
            if tp2 is None or not _rr_ok(entry, sl, tp2, float(params.get("min_rr", 1.0))):
                continue
            oi["take_profit"] = float(tp2)
            tp = tp2
        if not _rr_ok(entry, sl, tp, float(params.get("min_rr", 1.0))):
            continue
        dec["order_intent"] = oi
        out.append({"ts": int(o["ts"]), "branch": r.get("branch") or "xaut_ema_vp",
                    "decision": dec, "risk": r.get("risk"),
                    "release": "xaut_ema_vp", "strategy": "xaut_ema_vp"})
    return out


def _joint(obs: List[dict], snaps: List[Optional[dict]], params: dict, pending: int, prof: dict) -> List[dict]:
    """Joint conditional selector:
    - 1h RANGE: 15m rejection at POC/HVN/LVN/swing band -> fade toward POC.
    - 1h TREND: VAH/VAL role-flip acceptance + 15m retest -> continuation.
    Both branches are pre-declared and mutually exclusive by regime.
    """
    rp = dict(params); rp.update(params.get("range") or {})
    tp = dict(params); tp.update(params.get("trend") or {})
    rp.update({"mode": "context", "allow_range": True, "allow_trend": False, "trend_source": "ema_stack"})
    tp.update({"mode": "flip_retest", "trend_filter": "ema_stack"})
    out = _context(obs, snaps, rp, pending) + _flip_retest(obs, snaps, tp, pending, prof)
    out.sort(key=lambda x: int(x.get("ts") or 0))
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
    if mode == "context":
        return _context(observations, snaps, params, pending)
    if mode == "joint":
        return _joint(observations, snaps, params, pending, context["profile"])
    if mode == "vah_reject":
        return _vah_reject(observations, snaps, params, pending)
    if mode == "regime_break":
        return _regime_break(observations, snaps, params, pending)
    if mode == "ema_vp":
        return _ema_vp(observations, snaps, params, pending, cost, context)
    raise ValueError(f"unknown main_vp mode: {mode}")

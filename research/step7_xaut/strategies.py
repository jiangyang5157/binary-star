"""Clean sequence-strategy adapters for Step7 XAUT top Long & Short candidates (research only)."""
from __future__ import annotations


def _num(x):
    try:
        return float(x)
    except Exception:
        return None


def ny_pdvah_rejection_short(observations, dec_cfg, cost, pending, context=None):
    """London-NY overlap (12:00-17:00 UTC) Prior-Day VAH sweep & rejection Short (1h-ATR SL/TP)."""
    p = dec_cfg.get("params") or {}
    h_start = int(p.get("hour_start", 12))
    h_end = int(p.get("hour_end", 17))
    touch_atr = float(p.get("touch_atr", 0.5))
    min_atr_pct = float(p.get("min_atr_percentile", 40))
    stop_h_atr = float(p.get("stop_h_atr", 2.0))
    target_r = float(p.get("target_r", 3.0))
    out = []
    for o in observations:
        ctx = o.get("context") or {}
        hr = ctx.get("hour_utc")
        # Note: context.hour_utc uses bar close_ms (ts + 900_000) in builder._session, whereas
        # features.hour used pd.Timestamp(ts).hour (bar open_time)! Use open_time hour for consistency.
        import datetime
        open_hr = datetime.datetime.fromtimestamp(int(o["ts"]) / 1000, tz=datetime.timezone.utc).hour
        if not (h_start <= open_hr < h_end):
            continue
        mi = (o.get("timeframes") or {}).get("micro") or {}
        ma = (o.get("timeframes") or {}).get("macro") or {}
        lv = o.get("levels") or {}
        pd_lv = lv.get("prior_day") or {}
        pr = mi.get("price") or {}
        vo = mi.get("volatility") or {}
        h_vo = ma.get("volatility") or {}
        close = _num(pr.get("close")); high = _num(pr.get("high"))
        m_atr = _num((vo.get("atr") or {}).get("value"))
        atr_pct = _num((vo.get("atr") or {}).get("percentile"))
        h_atr = _num((h_vo.get("atr") or {}).get("value"))
        pd_vah = _num(pd_lv.get("vah"))
        if any(x is None for x in (close, high, m_atr, atr_pct, h_atr, pd_vah)) or h_atr <= 0:
            continue
        if atr_pct < min_atr_pct:
            continue
        if not (high >= pd_vah - touch_atr * m_atr and close < pd_vah):
            continue
        rd = stop_h_atr * h_atr
        sl = close + rd
        tp = close - target_r * rd
        out.append({
            "ts": int(o["ts"]), "branch": "ny_pdvah_rejection_short", "side": "short",
            "decision": {
                "action": "enter", "side": "short",
                "order_intent": {
                    "order_type": "market", "entry": round(close, 8),
                    "stop_loss": round(sl, 8), "take_profit": round(tp, 8),
                    "risk_pct": 0.5, "reward_risk": round(target_r, 4),
                    "reward_risk_net": None, "pending_timeout_min": 0,
                },
                "reason": f"ny_pdvah_short: hour={open_hr} high={high:.2f}>=pd_vah-buf close={close:.2f}<{pd_vah:.2f}",
                "reason_codes": ["ny_pdvah_rejection_short"],
                "evidence": {"hour": open_hr, "pd_vah": pd_vah, "h_atr": h_atr},
                "degraded": False, "degraded_reason": None,
            },
            "risk": {"checks": {"sl_atr": True, "rr": True, "rr_net": None}, "notes": []},
        })
    return out


def macro_vah_rejection_short(observations, dec_cfg, cost, pending, context=None):
    """24h Macro 1h-VAH sweep & rejection Short (1h-ATR SL/TP)."""
    p = dec_cfg.get("params") or {}
    touch_atr = float(p.get("touch_atr", 0.5))
    min_atr_pct = float(p.get("min_atr_percentile", 40))
    stop_h_atr = float(p.get("stop_h_atr", 2.0))
    target_r = float(p.get("target_r", 3.0))
    out = []
    for o in observations:
        mi = (o.get("timeframes") or {}).get("micro") or {}
        ma = (o.get("timeframes") or {}).get("macro") or {}
        pr = mi.get("price") or {}
        vo = mi.get("volatility") or {}
        h_vo = ma.get("volatility") or {}
        vp = ma.get("vp") or {}
        close = _num(pr.get("close")); high = _num(pr.get("high"))
        m_atr = _num((vo.get("atr") or {}).get("value"))
        atr_pct = _num((vo.get("atr") or {}).get("percentile"))
        h_atr = _num((h_vo.get("atr") or {}).get("value"))
        h_vah = _num(vp.get("vah"))
        if any(x is None for x in (close, high, m_atr, atr_pct, h_atr, h_vah)) or h_atr <= 0:
            continue
        if atr_pct < min_atr_pct:
            continue
        if not (high >= h_vah - touch_atr * m_atr and close < h_vah):
            continue
        rd = stop_h_atr * h_atr
        sl = close + rd
        tp = close - target_r * rd
        out.append({
            "ts": int(o["ts"]), "branch": "macro_vah_rejection_short", "side": "short",
            "decision": {
                "action": "enter", "side": "short",
                "order_intent": {
                    "order_type": "market", "entry": round(close, 8),
                    "stop_loss": round(sl, 8), "take_profit": round(tp, 8),
                    "risk_pct": 0.5, "reward_risk": round(target_r, 4),
                    "reward_risk_net": None, "pending_timeout_min": 0,
                },
                "reason": f"macro_vah_short: high={high:.2f}>=h_vah-buf close={close:.2f}<{h_vah:.2f}",
                "reason_codes": ["macro_vah_rejection_short"],
                "evidence": {"h_vah": h_vah, "h_atr": h_atr},
                "degraded": False, "degraded_reason": None,
            },
            "risk": {"checks": {"sl_atr": True, "rr": True, "rr_net": None}, "notes": []},
        })
    return out


def capitulation_bounce_long(observations, dec_cfg, cost, pending, context=None):
    """Macro capitulation exhaustion (1h ADX>=40, -DI > +DI) + micro RSI<35 bullish close Long."""
    p = dec_cfg.get("params") or {}
    min_adx = float(p.get("min_adx", 40.0))
    max_rsi = float(p.get("max_rsi", 35.0))
    min_clv = float(p.get("min_clv", 0.3))
    min_atr_pct = float(p.get("min_atr_percentile", 30))
    stop_h_atr = float(p.get("stop_h_atr", 2.5))
    target_r = float(p.get("target_r", 1.5))
    out = []
    for o in observations:
        mi = (o.get("timeframes") or {}).get("micro") or {}
        ma = (o.get("timeframes") or {}).get("macro") or {}
        pr = mi.get("price") or {}
        mo = mi.get("momentum") or {}
        vo = mi.get("volatility") or {}
        h_tr = ma.get("trend") or {}
        h_adx_d = h_tr.get("adx") or {}
        h_vo = ma.get("volatility") or {}
        close = _num(pr.get("close")); clv = _num(pr.get("clv"))
        rsi = _num(((mo.get("rsi") or {}).get("14") or {}).get("value"))
        atr_pct = _num((vo.get("atr") or {}).get("percentile"))
        h_atr = _num((h_vo.get("atr") or {}).get("value"))
        h_adx = _num(h_adx_d.get("value"))
        pdi = _num(h_adx_d.get("plus_di")); mdi = _num(h_adx_d.get("minus_di"))
        if any(x is None for x in (close, clv, rsi, atr_pct, h_atr, h_adx, pdi, mdi)) or h_atr <= 0:
            continue
        if h_adx < min_adx or (pdi - mdi) >= 0 or rsi >= max_rsi or clv <= min_clv or atr_pct < min_atr_pct:
            continue
        rd = stop_h_atr * h_atr
        sl = close - rd
        tp = close + target_r * rd
        out.append({
            "ts": int(o["ts"]), "branch": "capitulation_bounce_long", "side": "long",
            "decision": {
                "action": "enter", "side": "long",
                "order_intent": {
                    "order_type": "market", "entry": round(close, 8),
                    "stop_loss": round(sl, 8), "take_profit": round(tp, 8),
                    "risk_pct": 0.5, "reward_risk": round(target_r, 4),
                    "reward_risk_net": None, "pending_timeout_min": 0,
                },
                "reason": f"cap_bounce_long: h_adx={h_adx:.1f} rsi={rsi:.1f} clv={clv:.2f}",
                "reason_codes": ["capitulation_bounce_long"],
                "evidence": {"h_adx": h_adx, "rsi": rsi, "clv": clv, "h_atr": h_atr},
                "degraded": False, "degraded_reason": None,
            },
            "risk": {"checks": {"sl_atr": True, "rr": True, "rr_net": None}, "notes": []},
        })
    return out

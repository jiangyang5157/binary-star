"""BTC trend-pullback at EMA21 with LIMIT entry (research sequence strategy).

Long:  1h macro alignment bullish_stack; micro close > EMA200 and > EMA55; RSI14 < 50;
       micro close > EMA21; limit buy at EMA21; stop 2.5*ATR; target 6R; 120m pending;
      48h timeout; one-position.
Short: mirror (bearish_stack, close < EMA200/55, RSI14 > 50, close < EMA21, sell limit EMA21).
"""
from __future__ import annotations


def _num(x):
    try:
        return float(x)
    except Exception:
        return None


def trend_pullback_limit(observations, dec_cfg, cost, pending, context=None):
    p = (dec_cfg.get("params") or {})
    rsi_long_max = float(p.get("rsi_long_max", 50.0)); rsi_short_min = float(p.get("rsi_short_min", 50.0))
    stop_atr = float(p.get("stop_atr", 2.5)); target_r = float(p.get("target_r", 6.0))
    pending_min = int(p.get("pending_timeout_min", 120))
    require_trending = bool(p.get("require_macro_trending", False))
    out = []
    for o in observations:
        ma = (o.get("timeframes") or {}).get("macro") or {}
        mi = (o.get("timeframes") or {}).get("micro") or {}
        flags = (o.get("regime") or {}).get("flags") or {}
        if require_trending and not bool(flags.get("macro_trending")):
            continue
        align = str((ma.get("trend") or {}).get("alignment") or "")
        mt = mi.get("trend") or {}; mo = mi.get("momentum") or {}; pmi = mi.get("price") or {}; vmi = mi.get("volatility") or {}
        ema = mt.get("ema") or {}
        close = _num(pmi.get("close")); e21 = _num((ema.get("21") or {}).get("value")); e55 = _num((ema.get("55") or {}).get("value")); e200 = _num((ema.get("200") or {}).get("value"))
        rsi = _num(((mo.get("rsi") or {}).get("14") or {}).get("value")); atr = _num((vmi.get("atr") or {}).get("value"))
        if any(x is None for x in (close, e21, e55, e200, rsi, atr)) or atr <= 0:
            continue
        side = None
        if align == "bullish_stack" and close > e200 and close > e55 and rsi < rsi_long_max and close > e21:
            side = "long"
        elif align == "bearish_stack" and close < e200 and close < e55 and rsi > rsi_short_min and close < e21:
            side = "short"
        if side is None:
            continue
        limit = e21
        risk_dist = stop_atr * atr
        if side == "long":
            sl = limit - risk_dist; tp = limit + target_r * risk_dist
        else:
            sl = limit + risk_dist; tp = limit - target_r * risk_dist
        if not (min(sl, tp) < limit < max(sl, tp)):
            continue
        order = {"order_type": "limit", "entry": round(limit, 8), "limit_price": round(limit, 8),
                 "stop_loss": round(sl, 8), "take_profit": round(tp, 8),
                 "risk_pct": float(p.get("risk_pct", 0.5)),
                 "reward_risk": round(target_r, 4), "reward_risk_net": None,
                 "pending_timeout_min": pending_min}
        out.append({"ts": int(o["ts"]), "branch": "trend_pullback_limit", "side": side,
                    "decision": {"action": "enter", "side": side, "order_intent": order,
                                 "reason": f"trend_pullback_limit {side}: macro {align}; RSI14 {rsi:.2f}; close {close:.2f} vs EMA21 {e21:.2f}; limit {limit:.2f}; SL {sl:.2f}; TP {tp:.2f}",
                                 "reason_codes": ["trend_pullback_limit"], "evidence": {"macro_alignment": align, "rsi14": rsi, "ema21": e21, "atr": atr}, "degraded": False, "degraded_reason": None},
                    "risk": {"checks": {"sl_atr": True, "rr": True, "rr_net": None}, "notes": []}})
    return out

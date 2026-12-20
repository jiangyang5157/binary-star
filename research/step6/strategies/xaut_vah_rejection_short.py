"""XAUT VAH rejection short in macro bullish_stack (mean-reversion, short-only, Step6 research).

High touches macro VAH (within touch*ATR), close below VAH but above VAL; ATR>=30;
market next open short; SL=5*ATR; TP=1.5R; 72h horizon.
"""
from __future__ import annotations

def _num(x):
    try: return float(x)
    except Exception: return None

def xaut_vah_rejection_short(observations, dec_cfg, cost, pending, context=None):
    p = dec_cfg.get("params") or {}
    out = []
    for o in observations:
        ma = (o.get("timeframes") or {}).get("macro") or {}; mi = (o.get("timeframes") or {}).get("micro") or {}
        vp = ma.get("vp") or {}; pr = mi.get("price") or {}; vo = mi.get("volatility") or {}; tr = ma.get("trend") or {}
        close = _num(pr.get("close")); high = _num(pr.get("high")); atr = _num((vo.get("atr") or {}).get("value")); atr_pct = _num((vo.get("atr") or {}).get("percentile"))
        val = _num(vp.get("val")); vah = _num(vp.get("vah")); align = str(tr.get("alignment") or "")
        if any(x is None for x in (close, high, atr, val, vah)) or atr <= 0: continue
        if align != str(p.get("require_macro_alignment", "bullish_stack")): continue
        if atr_pct is None or atr_pct < float(p.get("min_atr_percentile", 30)): continue
        touch = float(p.get("touch_atr", 0.25))
        if not (high >= vah - touch * atr and close < vah and close > val): continue
        stop = float(p.get("atr_stop", 5.0)); tgt = float(p.get("target_r", 1.5))
        rd = stop * atr; sl = close + rd; tp = close - tgt * rd
        out.append({"ts": int(o["ts"]), "branch": "xaut_vah_rejection_short", "side": "short",
                    "decision": {"action": "enter", "side": "short",
                                 "order_intent": {"order_type": "market", "entry": round(close, 8), "stop_loss": round(sl, 8), "take_profit": round(tp, 8), "risk_pct": float(p.get("risk_pct", 0.5)), "reward_risk": round(tgt, 4), "reward_risk_net": None, "pending_timeout_min": 0},
                                 "reason": f"xaut_vah_rejection_short: macro {align}; high {high:.2f} >= VAH {vah:.2f}-{touch}ATR; close {close:.2f} back below VAH; SL {sl:.2f}; TP {tp:.2f}",
                                 "reason_codes": ["xaut_vah_rejection_short"], "evidence": {"macro_alignment": align, "val": val, "vah": vah, "high": high, "close": close, "atr": atr, "atr_percentile": atr_pct}, "degraded": False, "degraded_reason": None},
                    "risk": {"checks": {"sl_atr": True, "rr": True, "rr_net": None}, "notes": []}})
    return out

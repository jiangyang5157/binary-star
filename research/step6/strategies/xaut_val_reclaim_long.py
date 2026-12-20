"""XAUT VAL reclaim long (mean-reversion, long-only, Step6 research).

Sweep of macro VAL: bar low <= macro VAL + touch*ATR, close back inside VA (>VAL, <VAH);
ATR percentile >=30; market next open; SL=5*ATR; TP=20R (effectively timeout); 72h horizon.
"""
from __future__ import annotations

def _num(x):
    try: return float(x)
    except Exception: return None

def xaut_val_reclaim_long(observations, dec_cfg, cost, pending, context=None):
    p = dec_cfg.get("params") or {}
    out = []
    for o in observations:
        ma = (o.get("timeframes") or {}).get("macro") or {}; mi = (o.get("timeframes") or {}).get("micro") or {}
        vp = ma.get("vp") or {}; pr = mi.get("price") or {}; vo = mi.get("volatility") or {}
        close = _num(pr.get("close")); low = _num(pr.get("low")); atr = _num((vo.get("atr") or {}).get("value")); atr_pct = _num((vo.get("atr") or {}).get("percentile"))
        val = _num(vp.get("val")); vah = _num(vp.get("vah"))
        if any(x is None for x in (close, low, atr, val, vah)) or atr <= 0: continue
        if atr_pct is None or atr_pct < float(p.get("min_atr_percentile", 30)): continue
        touch = float(p.get("touch_atr", 0.5))
        if not (low <= val + touch * atr and close > val and close < vah): continue
        stop = float(p.get("atr_stop", 5.0)); tgt = float(p.get("target_r", 20.0))
        rd = stop * atr; sl = close - rd; tp = close + tgt * rd
        out.append({"ts": int(o["ts"]), "branch": "xaut_val_reclaim_long", "side": "long",
                    "decision": {"action": "enter", "side": "long",
                                 "order_intent": {"order_type": "market", "entry": round(close, 8), "stop_loss": round(sl, 8), "take_profit": round(tp, 8), "risk_pct": float(p.get("risk_pct", 0.5)), "reward_risk": round(tgt, 4), "reward_risk_net": None, "pending_timeout_min": 0},
                                 "reason": f"xaut_val_reclaim_long: low {low:.2f} <= VAL {val:.2f}+{touch}ATR; close {close:.2f} back in VA; SL {sl:.2f}; TP {tp:.2f}",
                                 "reason_codes": ["xaut_val_reclaim_long"], "evidence": {"mid": "macro", "val": val, "vah": vah, "low": low, "close": close, "atr": atr, "atr_percentile": atr_pct}, "degraded": False, "degraded_reason": None},
                    "risk": {"checks": {"sl_atr": True, "rr": True, "rr_net": None}, "notes": []}})
    return out

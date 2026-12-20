"""XAUTUSDT short-only trend-pullback at micro EMA21 (Step6 research sequence).

Macro 1h bearish_stack + ATR percentile filter >=50; 15m close below EMA21; sell LIMIT at EMA21;
stop 5x micro ATR; target 20R (effectively timeout exit); 48h timeout; pending 120m; one-position.
Research only; no live binding.
"""
from __future__ import annotations


def _num(x):
    try: return float(x)
    except Exception: return None


def xaut_trend_pullback_short(observations, dec_cfg, cost, pending, context=None):
    p = dec_cfg.get("params") or {}
    pending_min = int(p.get("pending_timeout_min", 120))
    out = []
    for o in observations:
        ma = (o.get("timeframes") or {}).get("macro") or {}
        mi = (o.get("timeframes") or {}).get("micro") or {}
        flags = (o.get("regime") or {}).get("flags") or {}
        align = str((ma.get("trend") or {}).get("alignment") or "")
        pr = mi.get("price") or {}; tr = mi.get("trend") or {}; vo = mi.get("volatility") or {}; ema = tr.get("ema") or {}
        close = _num(pr.get("close")); high = _num(pr.get("high")); atr = _num((vo.get("atr") or {}).get("value")); atr_pct = _num((vo.get("atr") or {}).get("percentile"))
        ema21 = _num((ema.get("21") or {}).get("value")); ema55 = _num((ema.get("55") or {}).get("value"))
        if any(x is None for x in (close, atr, ema21, ema55)) or atr <= 0:
            continue
        if align != "bearish_stack": continue
        if atr_pct is None or atr_pct < float(p.get("min_atr_percentile", 50)): continue
        if close >= ema21: continue  # only pullback below EMA21; sell limit at EMA21
        if bool(p.get("require_below_ema55", True)) and not (close < ema55): continue
        limit = ema21
        risk_dist = float(p.get("atr_stop", 5.0)) * atr
        target_r = float(p.get("target_r", 20.0))
        sl = limit + risk_dist; tp = limit - target_r * risk_dist
        if not (tp < limit < sl): continue
        out.append({"ts": int(o["ts"]), "branch": "xaut_trend_pullback_short", "side": "short",
                    "decision": {"action": "enter", "side": "short",
                                 "order_intent": {"order_type": "limit", "entry": round(limit, 8), "limit_price": round(limit, 8),
                                                  "stop_loss": round(sl, 8), "take_profit": round(tp, 8),
                                                  "risk_pct": float(p.get("risk_pct", 0.5)), "reward_risk": round(target_r, 4),
                                                  "reward_risk_net": None, "pending_timeout_min": pending_min},
                                 "reason": f"xaut_trend_pullback_short: macro {align}; ATR pct {atr_pct:.1f}; close {close:.2f} < EMA21 {ema21:.2f}; limit EMA21; SL {sl:.2f}; TP {tp:.2f}",
                                 "reason_codes": ["xaut_trend_pullback_short"], "evidence": {"macro_alignment": align, "atr": atr, "atr_percentile": atr_pct, "ema21": ema21, "ema55": ema55, "close": close, "flags": {k: flags.get(k) for k in ("macro_trend_down", "macro_trend_range")}}, "degraded": False, "degraded_reason": None},
                    "risk": {"checks": {"sl_atr": True, "rr": True, "rr_net": None}, "notes": []}})
    return out

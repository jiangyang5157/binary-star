"""BTC short-only CVD-divergence exhaustion (research sequence strategy).

At each 15m decision: if the just-closed bar's high made a new 40-bar high AND the
micro CVD state is bearish (price strength vs negative flow), submit a SHORT market
order at the next open. SL = 4 x micro ATR above current close; TP = 2.5R; 48h timeout.
One-position/busy; research only; short-only mean-reversion/exhaustion asset.
"""
from __future__ import annotations
from collections import deque


def _num(x):
    try:
        return float(x)
    except Exception:
        return None


def extreme_cvd_short(observations, dec_cfg, cost, pending, context=None):
    p = dec_cfg.get("params") or {}
    lookback = int(p.get("lookback", 40)); stop_atr = float(p.get("stop_atr", 4.0)); target_r = float(p.get("target_r", 2.5))
    min_wick = float(p.get("min_upper_wick", 0.0))
    highs = deque(maxlen=lookback)
    out = []
    for o in observations:
        mi = (o.get("timeframes") or {}).get("micro") or {}
        pr = mi.get("price") or {}; tr = mi.get("trend") or {}; mo = mi.get("momentum") or {}; vo = mi.get("volatility") or {}; vu = mi.get("volume") or {}
        close = _num(pr.get("close")); high = _num(pr.get("high")); atr = _num((vo.get("atr") or {}).get("value")); cvd = str((vu.get("cvd") or {}).get("state") or "")
        wick = _num(pr.get("upper_wick_ratio"))
        if len(highs) == lookback and None not in (close, high, atr) and atr > 0:
            prior_high = max(highs)
            if high >= prior_high and cvd == "bear" and (min_wick <= 0 or (wick is not None and wick >= min_wick)):
                risk_dist = stop_atr * atr
                sl = close + risk_dist; tp = close - target_r * risk_dist
                out.append({"ts": int(o["ts"]), "branch": "extreme_cvd_short", "side": "short",
                            "decision": {"action": "enter", "side": "short",
                                         "order_intent": {"order_type": "market", "entry": round(close, 8), "stop_loss": round(sl, 8), "take_profit": round(tp, 8), "risk_pct": float(p.get("risk_pct", 0.5)), "reward_risk": round(target_r, 4), "reward_risk_net": None, "pending_timeout_min": 0},
                                         "reason": f"extreme_cvd_short: new {lookback}-bar high {high:.2f} >= prior {prior_high:.2f}; CVD bear; close {close:.2f}; SL {sl:.2f}; TP {tp:.2f}",
                                         "reason_codes": ["extreme_cvd_short"], "evidence": {"lookback": lookback, "prior_high": prior_high, "high": high, "close": close, "cvd_state": cvd, "upper_wick": wick, "atr": atr}, "degraded": False, "degraded_reason": None},
                            "risk": {"checks": {"sl_atr": True, "rr": True, "rr_net": None}, "notes": []}})
        if high is not None:
            highs.append(high)
    return out

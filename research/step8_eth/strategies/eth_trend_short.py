"""ETH spot-margin trend-following SHORT (Step8 research candidate; no timeout in live)."""
from __future__ import annotations

def _num(x):
    try: return float(x)
    except Exception: return None

def eth_trend_short(observations, dec_cfg, cost, pending, context=None):
    p = dec_cfg.get("params") or {}
    rsi_min=float(p.get("rsi_min",60.0)); atr_min=float(p.get("min_atr_percentile",40))
    stop_atr=float(p.get("atr_stop",2.5)); target_r=float(p.get("target_r",8.0))
    out=[]
    for o in observations:
        ma=(o.get("timeframes") or {}).get("macro") or {}; mi=(o.get("timeframes") or {}).get("micro") or {}
        tr=ma.get("trend") or {}; mtr=mi.get("trend") or {}; mo=mi.get("momentum") or {}; pr=mi.get("price") or {}; vo=mi.get("volatility") or {}
        align=str(tr.get("alignment") or "")
        close=_num(pr.get("close")); atr=_num((vo.get("atr") or {}).get("value")); atr_pct=_num((vo.get("atr") or {}).get("percentile")); rsi=_num(((mo.get("rsi") or {}).get("14") or {}).get("value"))
        if any(x is None for x in (close,atr,atr_pct,rsi)) or atr<=0: continue
        if align!="bearish_stack": continue
        if rsi<=rsi_min: continue
        if atr_pct<atr_min: continue
        rd=stop_atr*atr; entry=close; sl=entry+rd; tp=entry-target_r*rd
        out.append({"ts":int(o["ts"]),"branch":"eth_trend_short","side":"short",
            "decision":{"action":"enter","side":"short","order_intent":{"order_type":"market","entry":round(entry,8),"stop_loss":round(sl,8),"take_profit":round(tp,8),"risk_pct":0.5,"reward_risk":round(target_r,4),"reward_risk_net":None,"pending_timeout_min":0},
                "reason":f"eth_trend_short: bearish_stack; RSI14 {rsi:.2f}>{rsi_min}; ATR pct {atr_pct:.1f}>={atr_min}; close {close:.2f}; SL {sl:.2f}; TP {tp:.2f}","reason_codes":["eth_trend_short"],"evidence":{"macro_alignment":align,"rsi14":rsi,"atr_percentile":atr_pct,"atr":atr},"degraded":False,"degraded_reason":None},
            "risk":{"checks":{"sl_atr":True,"rr":True,"rr_net":None},"notes":[]}})
    return out

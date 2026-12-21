"""ETH long breakout candidate (Step8 long regime research): close > prior N-bar high; ATR filter."""
from __future__ import annotations
from collections import deque
def _num(x):
    try: return float(x)
    except Exception: return None
def eth_long_breakout(observations, dec_cfg, cost, pending, context=None):
    p=dec_cfg.get('params') or {}; n=int(p.get('lookback',40)); atr_min=float(p.get('min_atr_percentile',60)); stop_atr=float(p.get('atr_stop',4)); target_r=float(p.get('target_r',6))
    out=[]; highs=deque(maxlen=n)
    for o in observations:
        mi=(o.get('timeframes') or {}).get('micro') or {}; pr=mi.get('price') or {}; vo=mi.get('volatility') or {}
        close=_num(pr.get('close')); high=_num(pr.get('high')); atr=_num((vo.get('atr') or {}).get('value')); atr_pct=_num((vo.get('atr') or {}).get('percentile'))
        prior_hi=max(highs) if len(highs)==n else None
        if high is not None: highs.append(high)
        if close is None or atr is None or atr_pct is None or atr<=0 or prior_hi is None: continue
        if not (close>prior_hi and atr_pct>=atr_min): continue
        rd=stop_atr*atr; sl=close-rd; tp=close+target_r*rd
        out.append({'ts':int(o['ts']),'branch':'eth_long_breakout','side':'long','decision':{'action':'enter','side':'long','order_intent':{'order_type':'market','entry':round(close,8),'stop_loss':round(sl,8),'take_profit':round(tp,8),'risk_pct':0.5,'reward_risk':round(target_r,4),'reward_risk_net':None,'pending_timeout_min':0},'reason':f'eth_long_breakout: close {close:.2f}>prior {n}-bar high {prior_hi:.2f}; ATR pct {atr_pct:.1f}>={atr_min}; SL {sl:.2f}; TP {tp:.2f}','reason_codes':['eth_long_breakout'],'evidence':{'prior_high':prior_hi,'atr_pct':atr_pct,'atr':atr},'degraded':False,'degraded_reason':None},'risk':{'checks':{'sl_atr':True,'rr':True,'rr_net':None},'notes':[]}})
    return out

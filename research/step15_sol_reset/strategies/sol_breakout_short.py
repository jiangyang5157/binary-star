"""SOL short-only fresh breakout: ma2_slope, all sessions, n20, ATR>=60, vol>=1.2, 5ATR stop, 8R TP; no EMA200."""
from __future__ import annotations
from collections import deque
from datetime import datetime, timezone
def _num(x):
    try: return float(x)
    except Exception: return None
def _bear(o):
    ma=(o.get('timeframes') or {}).get('macro') or {}; tr=ma.get('trend') or {}; ema=tr.get('ema') or {}; c=_num((ma.get('price') or {}).get('close')); e21=_num((ema.get('21') or {}).get('value')); e55=_num((ema.get('55') or {}).get('value')); s21=_num((ema.get('21') or {}).get('slope_atr')); s55=_num((ema.get('55') or {}).get('slope_atr'))
    if any(x is None for x in (e21,e55,s21,s55,c)): return None
    return 'short' if (e21<e55 and s21<0 and s55<0) else None
def sol_breakout_short(observations, dec_cfg, cost, pending, context=None):
    p=dec_cfg.get('params') or {}; n=int(p.get('lookback',20)); atr_min=float(p.get('min_atr_percentile',60)); vr_min=float(p.get('min_vol_ratio',1.2)); stop_atr=float(p.get('atr_stop',5.0)); target_r=float(p.get('target_r',8.0)); out=[]; lows=deque(maxlen=n)
    for o in observations:
        mi=(o.get('timeframes') or {}).get('micro') or {}; pr=mi.get('price') or {}; vo=mi.get('volatility') or {}; vol=mi.get('volume') or {}; vv=vol.get('volume') or {}
        low=_num(pr.get('low')); close=_num(pr.get('close')); atr=_num((vo.get('atr') or {}).get('value')); atr_pct=_num((vo.get('atr') or {}).get('percentile')); vr=_num(vv.get('ratio_vs_ma'))
        prior_lo=min(lows) if len(lows)==n else None
        if low is not None: lows.append(low)
        if any(x is None for x in (low,close,atr,atr_pct,vr)) or atr<=0 or prior_lo is None: continue
        if atr_pct<atr_min or vr<vr_min: continue
        if _bear(o)!='short' or not (close<prior_lo): continue
        rd=stop_atr*atr; entry=close; sl=entry+rd; tp=entry-target_r*rd
        out.append({'ts':int(o['ts']),'branch':'sol_breakout_short','side':'short','decision':{'action':'enter','side':'short','order_intent':{'order_type':'market','entry':round(entry,8),'stop_loss':round(sl,8),'take_profit':round(tp,8),'risk_pct':0.5,'reward_risk':round(target_r,4),'reward_risk_net':None,'pending_timeout_min':0},'reason':f'sol_breakout_short n={n} atr_pct={atr_pct:.1f} vr={vr:.2f} short SL={sl:.2f} TP={tp:.2f}','reason_codes':['sol_breakout_short'],'evidence':{'n':n,'atr_pct':atr_pct,'vr':vr},'degraded':False,'degraded_reason':None},'risk':{'checks':{'sl_atr':True,'rr':True,'rr_net':None},'notes':[]}})
    return out

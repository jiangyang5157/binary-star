"""BTC high-frequency fresh short: 48-bar low breakdown, weekday, no trend; 3ATR SL, 4R TP."""
from __future__ import annotations
from collections import deque
from datetime import datetime, timezone

def _num(x):
    try: return float(x)
    except Exception: return None

def btc_hf_short(observations, dec_cfg, cost, pending, context=None):
    p=dec_cfg.get('params') or {}
    look=int(p.get('lookback',48)); stop_atr=float(p.get('atr_stop',3.0)); target_r=float(p.get('target_r',4.0))
    atr_min=float(p.get('min_atr_percentile',0.0)); vr_min=float(p.get('min_vol_ratio',0.0)); session=str(p.get('session','asia'))
    out=[]; lows=deque(maxlen=look)
    for o in observations:
        dt=datetime.fromtimestamp(int(o['ts'])/1000,tz=timezone.utc)
        h=dt.hour; w=dt.weekday()<5
        if session=='all': pass
        elif session=='weekday':
            if not w: continue
        elif session=='london_ny':
            if not (w and 7<=h<21): continue
        elif session=='ny_overlap':
            if not (w and 12<=h<17): continue
        elif session=='asia':
            if not (w and 0<=h<7): continue
        else: raise ValueError(session)
        mi=(o.get('timeframes') or {}).get('micro') or {}; pr=mi.get('price') or {}; vo=mi.get('volatility') or {}; vol=mi.get('volume') or {}; vv=vol.get('volume') or {}
        low=_num(pr.get('low')); close=_num(pr.get('close')); atr=_num((vo.get('atr') or {}).get('value')); atr_pct=_num((vo.get('atr') or {}).get('percentile')); vr=_num(vv.get('ratio_vs_ma'))
        prior=min(lows) if len(lows)==look else None
        if low is not None: lows.append(low)
        if any(x is None for x in (low,close,atr,atr_pct,vr)) or atr<=0 or prior is None: continue
        if atr_pct<atr_min or vr<vr_min: continue
        if not (close<prior): continue
        rd=stop_atr*atr; entry=close; sl=entry+rd; tp=entry-target_r*rd
        out.append({'ts':int(o['ts']),'branch':'btc_hf_short','side':'short','decision':{'action':'enter','side':'short','order_intent':{'order_type':'market','entry':round(entry,8),'stop_loss':round(sl,8),'take_profit':round(tp,8),'risk_pct':0.5,'reward_risk':round(target_r,4),'reward_risk_net':None,'pending_timeout_min':0},'reason':f'btc_hf_short look={look} low<{prior:.2f} ATR={atr:.2f} SL={sl:.2f} TP={tp:.2f}','reason_codes':['btc_hf_short'],'evidence':{'lookback':look,'prior_low':prior,'atr':atr,'atr_pct':atr_pct},'degraded':False,'degraded_reason':None},'risk':{'checks':{'sl_atr':True,'rr':True,'rr_net':None},'notes':[]}})
    return out

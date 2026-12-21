"""XAUT fresh prior-day VAH rejection short (no trend; hypothesis test only)."""
from __future__ import annotations
from datetime import datetime, timezone
def _num(x):
    try: return float(x)
    except Exception: return None
def xaut_pdva_short(observations, dec_cfg, cost, pending, context=None):
    p=dec_cfg.get('params') or {}; atr_min=float(p.get('min_atr_percentile',60)); stop_atr=float(p.get('atr_stop',3.5)); target_r=float(p.get('target_r',3.0)); out=[]
    for o in observations:
        dt=datetime.fromtimestamp(int(o['ts'])/1000,tz=timezone.utc); h=dt.hour; wd=dt.weekday(); weekend=wd>=5
        if weekend: continue
        mi=(o.get('timeframes') or {}).get('micro') or {}; pr=mi.get('price') or {}; vo=mi.get('volatility') or {}; lv=(o.get('levels') or {}).get('prior_day') or {}
        high=_num(pr.get('high')); close=_num(pr.get('close')); atr=_num((vo.get('atr') or {}).get('value')); atr_pct=_num((vo.get('atr') or {}).get('percentile')); vah=_num(lv.get('vah'))
        if any(x is None for x in (high,close,atr,atr_pct,vah)) or atr<=0 or atr_pct<atr_min: continue
        if not (high>=vah and close<vah): continue
        rd=stop_atr*atr; entry=close; sl=entry+rd; tp=entry-target_r*rd
        out.append({'ts':int(o['ts']),'branch':'xaut_pdva_short','side':'short','decision':{'action':'enter','side':'short','order_intent':{'order_type':'market','entry':round(entry,8),'stop_loss':round(sl,8),'take_profit':round(tp,8),'risk_pct':0.5,'reward_risk':target_r,'reward_risk_net':None,'pending_timeout_min':0},'reason':f'xaut_pdva_short weekday atr>= {atr_min} high {high:.2f} >= pd_vah {vah:.2f}; close {close:.2f} < vah; SL {sl:.2f}; TP {tp:.2f}','reason_codes':['xaut_pdva_short'],'evidence':{'session':'weekday','atr_pct':atr_pct,'pd_vah':vah,'high':high,'close':close},'degraded':False,'degraded_reason':None},'risk':{'checks':{'rr':True,'rr_net':None,'sl_atr':True},'notes':[]}})
    return out

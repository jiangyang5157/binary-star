"""BTC fresh 21/55 breakout, asia/weekday, no EMA200; EMA8 optional."""
from __future__ import annotations
from collections import deque
from datetime import datetime, timezone
def _num(x):
    try: return float(x)
    except Exception: return None
def _trend(o, mode):
    ma=(o.get('timeframes') or {}).get('macro') or {}; tr=ma.get('trend') or {}; ema=tr.get('ema') or {}; c=_num((ma.get('price') or {}).get('close'))
    e8=_num((ema.get('8') or {}).get('value')); e21=_num((ema.get('21') or {}).get('value')); e55=_num((ema.get('55') or {}).get('value'))
    s8=_num((ema.get('8') or {}).get('slope_atr')); s21=_num((ema.get('21') or {}).get('slope_atr')); s55=_num((ema.get('55') or {}).get('slope_atr'))
    if any(x is None for x in (e8,e21,e55,c)): return False,False
    if mode=='ma2': return e21>e55, e21<e55
    if mode=='ma2_px55': return (e21>e55 and c>e55), (e21<e55 and c<e55)
    if mode=='ma3': return (e8>e21>e55), (e8<e21<e55)
    if mode=='ma3_px55': return (e8>e21>e55 and c>e55), (e8<e21<e55 and c<e55)
    if mode=='ma2_slope': return (e21>e55 and s21>0 and s55>0), (e21<e55 and s21<0 and s55<0)
    if mode=='ma3_slope': return (e8>e21>e55 and s8>0 and s21>0 and s55>0), (e8<e21<e55 and s8<0 and s21<0 and s55<0)
    raise ValueError(mode)
def _session(o, name):
    dt=datetime.fromtimestamp(int(o['ts'])/1000,tz=timezone.utc); h=dt.hour; w=dt.weekday()<5
    if name=='all': return True
    if name=='weekday': return w
    if name=='london_ny': return w and 7<=h<21
    if name=='ny_overlap': return w and 12<=h<17
    if name=='asia': return w and 0<=h<7
    raise ValueError(name)
def btc_breakout(observations, dec_cfg, cost, pending, context=None):
    p=dec_cfg.get('params') or {}; mode=str(p.get('trend_mode','ma2_slope')); session=str(p.get('session','asia')); n=int(p.get('lookback',20)); atr_min=float(p.get('min_atr_percentile',60)); vr_min=float(p.get('min_vol_ratio',1.2)); stop_atr=float(p.get('atr_stop',5.0)); target_r=float(p.get('target_r',8.0))
    highs=deque(maxlen=n); lows=deque(maxlen=n); out=[]
    for o in observations:
        mi=(o.get('timeframes') or {}).get('micro') or {}; pr=mi.get('price') or {}; vo=mi.get('volatility') or {}; vol=mi.get('volume') or {}; vv=vol.get('volume') or {}
        high=_num(pr.get('high')); low=_num(pr.get('low')); close=_num(pr.get('close')); atr=_num((vo.get('atr') or {}).get('value')); atr_pct=_num((vo.get('atr') or {}).get('percentile')); vr=_num(vv.get('ratio_vs_ma'))
        prior_hi=max(highs) if len(highs)==n else None; prior_lo=min(lows) if len(lows)==n else None
        if high is not None: highs.append(high)
        if low is not None: lows.append(low)
        if any(x is None for x in (high,low,close,atr,atr_pct,vr)) or atr<=0 or prior_hi is None: continue
        if not _session(o,session) or atr_pct<atr_min or vr<vr_min: continue
        bull,bear=_trend(o,mode); side=None
        if bull and close>prior_hi: side='long'; rd=stop_atr*atr; sl=close-rd; tp=close+target_r*rd
        elif bear and close<prior_lo: side='short'; rd=stop_atr*atr; sl=close+rd; tp=close-target_r*rd
        else: continue
        out.append({'ts':int(o['ts']),'branch':'btc_breakout','side':side,'decision':{'action':'enter','side':side,'order_intent':{'order_type':'market','entry':round(close,8),'stop_loss':round(sl,8),'take_profit':round(tp,8),'risk_pct':0.5,'reward_risk':round(target_r,4),'reward_risk_net':None,'pending_timeout_min':0},'reason':f'btc_breakout {mode} {session} n={n} atr_pct={atr_pct:.1f} vr={vr:.2f} {side} SL={sl:.2f} TP={tp:.2f}','reason_codes':['btc_breakout'],'evidence':{'mode':mode,'session':session,'atr_pct':atr_pct,'vr':vr},'degraded':False,'degraded_reason':None},'risk':{'checks':{'sl_atr':True,'rr':True,'rr_net':None},'notes':[]}})
    return out

"""SOL short-only fresh breakout: ma3_slope, ny_overlap, n20, ATR>=40, vol>=1.2, 3ATR stop, 4R TP; no EMA200."""
from __future__ import annotations
from collections import deque
from datetime import datetime, timezone
def _num(x):
    try: return float(x)
    except Exception: return None
def sol_breakout_short_ma3(observations, dec_cfg, cost, pending, context=None):
    p=dec_cfg.get('params') or {}; n=int(p.get('lookback',20)); atr_min=float(p.get('min_atr_percentile',40)); vr_min=float(p.get('min_vol_ratio',1.2)); stop_atr=float(p.get('atr_stop',3.0)); target_r=float(p.get('target_r',4.0)); mode=str(p.get('trend_mode','ma3_slope')); session=str(p.get('session','ny_overlap')); out=[]; lows=deque(maxlen=n)
    for o in observations:
        dt=datetime.fromtimestamp(int(o['ts'])/1000,tz=timezone.utc); h=dt.hour; w=dt.weekday()<5
        in_sess=True if session=='all' else (w if session=='weekday' else (w and 7<=h<21 if session=='london_ny' else (w and 12<=h<17 if session=='ny_overlap' else w and h<7)))
        if not in_sess: continue
        mi=(o.get('timeframes') or {}).get('micro') or {}; pr=mi.get('price') or {}; vo=mi.get('volatility') or {}; vol=mi.get('volume') or {}; vv=vol.get('volume') or {}
        low=_num(pr.get('low')); close=_num(pr.get('close')); atr=_num((vo.get('atr') or {}).get('value')); atr_pct=_num((vo.get('atr') or {}).get('percentile')); vr=_num(vv.get('ratio_vs_ma'))
        prior_lo=min(lows) if len(lows)==n else None
        if low is not None: lows.append(low)
        if any(x is None for x in (low,close,atr,atr_pct,vr)) or atr<=0 or prior_lo is None: continue
        if atr_pct<atr_min or vr<vr_min: continue
        ma=(o.get('timeframes') or {}).get('macro') or {}; tr=ma.get('trend') or {}; ema=tr.get('ema') or {};
        e8=_num((ema.get('8') or {}).get('value')); e21=_num((ema.get('21') or {}).get('value')); e55=_num((ema.get('55') or {}).get('value')); s8=_num((ema.get('8') or {}).get('slope_atr')); s21=_num((ema.get('21') or {}).get('slope_atr')); s55=_num((ema.get('55') or {}).get('slope_atr'))
        if any(x is None for x in (e8,e21,e55,s8,s21,s55)): continue
        if mode=='ma3_slope': bear=(e8<e21<e55 and s8<0 and s21<0 and s55<0)
        elif mode=='ma3': bear=(e8<e21<e55)
        elif mode=='ma3_px55': bear=(e8<e21<e55 and close<e55)
        elif mode=='ma2_slope': bear=(e21<e55 and s21<0 and s55<0)
        else: raise ValueError(mode)
        if not bear: continue
        if not (close<prior_lo): continue
        rd=stop_atr*atr; entry=close; sl=entry+rd; tp=entry-target_r*rd
        out.append({'ts':int(o['ts']),'branch':'sol_breakout_short_ma3','side':'short','decision':{'action':'enter','side':'short','order_intent':{'order_type':'market','entry':round(entry,8),'stop_loss':round(sl,8),'take_profit':round(tp,8),'risk_pct':0.5,'reward_risk':round(target_r,4),'reward_risk_net':None,'pending_timeout_min':0},'reason':f'sol_breakout_short_ma3 n={n} atr_pct={atr_pct:.1f} vr={vr:.2f} short SL={sl:.2f} TP={tp:.2f}','reason_codes':['sol_breakout_short_ma3'],'evidence':{'n':n,'atr_pct':atr_pct,'vr':vr},'degraded':False,'degraded_reason':None},'risk':{'checks':{'sl_atr':True,'rr':True,'rr_net':None},'notes':[]}})
    return out

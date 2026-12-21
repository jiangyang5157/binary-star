"""XAUT fresh 21/55 breakout research candidate: london_ny weekday, n20 prior high/low, both sides."""
from __future__ import annotations
from collections import deque
from datetime import datetime, timezone
def _num(x):
    try: return float(x)
    except Exception: return None
def xaut_breakout(observations, dec_cfg, cost, pending, context=None):
    p=dec_cfg.get('params') or {}; n=int(p.get('lookback',20)); atr_min=float(p.get('min_atr_percentile',20)); stop_atr=float(p.get('atr_stop',5.0)); target_r=float(p.get('target_r',8.0)); session=str(p.get('session','london_ny')); mode=str(p.get('trend_mode','ma3_px55'))
    out=[]; highs=deque(maxlen=n); lows=deque(maxlen=n)
    for o in observations:
        # IMPORTANT: research features hour/dow are bar-open UTC; observation context.hour_utc/weekday_utc are bar-CLOSE. Use bar-open for parity with scan/old ny.
        dt=datetime.fromtimestamp(int(o['ts'])/1000, tz=timezone.utc); h=dt.hour; wd=dt.weekday(); weekend=wd>=5
        ma=(o.get('timeframes') or {}).get('macro') or {}; mi=(o.get('timeframes') or {}).get('micro') or {}
        tr=ma.get('trend') or {}; ema=tr.get('ema') or {}; mtr=mi.get('trend') or {}; pr=mi.get('price') or {}; vo=mi.get('volatility') or {}; mtr_ema=mtr.get('ema') or {}
        e8=_num((ema.get('8') or {}).get('value')); e21=_num((ema.get('21') or {}).get('value')); e55=_num((ema.get('55') or {}).get('value')); hc=_num((ma.get('price') or {}).get('close'))
        high=_num(pr.get('high')); low=_num(pr.get('low')); close=_num(pr.get('close')); atr=_num((vo.get('atr') or {}).get('value')); atr_pct=_num((vo.get('atr') or {}).get('percentile'))
        prior_hi=max(highs) if len(highs)==n else None; prior_lo=min(lows) if len(lows)==n else None
        if high is not None: highs.append(high)
        if low is not None: lows.append(low)
        if any(x is None for x in (e8,e21,e55,hc,high,low,close,atr,atr_pct)) or atr<=0 or prior_hi is None: continue
        in_session = (not weekend) and (7<=h<21) if session=='london_ny' else True
        if session=='weekday' and weekend: in_session=False
        if not in_session or atr_pct<atr_min: continue
        if mode=='ma3_px55': bull=(e8>e21>e55 and hc>e55); bear=(e8<e21<e55 and hc<e55)
        elif mode=='ma3': bull=(e8>e21>e55); bear=(e8<e21<e55)
        else: bull=(e21>e55); bear=(e21<e55)
        side=None; entry=close; sl=None; tp=None
        if bull and close>prior_hi: side='long'; rd=stop_atr*atr; sl=entry-rd; tp=entry+target_r*rd
        elif bear and close<prior_lo: side='short'; rd=stop_atr*atr; sl=entry+rd; tp=entry-target_r*rd
        if side is None: continue
        out.append({'ts':int(o['ts']),'branch':'xaut_breakout','side':side,'decision':{'action':'enter','side':side,'order_intent':{'order_type':'market','entry':round(entry,8),'stop_loss':round(sl,8),'take_profit':round(tp,8),'risk_pct':0.5,'reward_risk':round(target_r,4),'reward_risk_net':None,'pending_timeout_min':0},'reason':f'xaut_breakout {mode} {session} n={n} atr_pct={atr_pct:.1f} {side}; close={close:.2f}; SL={sl:.2f}; TP={tp:.2f}','reason_codes':['xaut_breakout'],'evidence':{'mode':mode,'session':session,'lookback':n,'atr_pct':atr_pct},'degraded':False,'degraded_reason':None},'risk':{'checks':{'sl_atr':True,'rr':True,'rr_net':None},'notes':[]}})
    return out

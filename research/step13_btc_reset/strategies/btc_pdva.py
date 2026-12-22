"""BTC fresh prior-day VAH/VAL mean reversion with 21/55 trend backdrop; no EMA200."""
from __future__ import annotations
from datetime import datetime, timezone
def _num(x):
    try: return float(x)
    except Exception: return None
def btc_pdva(observations, dec_cfg, cost, pending, context=None):
    p=dec_cfg.get('params') or {}; session=str(p.get('session','london_ny')); atr_min=float(p.get('min_atr_percentile',20)); stop_atr=float(p.get('atr_stop',5.0)); target_r=float(p.get('target_r',4.0)); mode=str(p.get('trend_mode','ma2')); out=[]
    for o in observations:
        dt=datetime.fromtimestamp(int(o['ts'])/1000,tz=timezone.utc); h=dt.hour; w=dt.weekday()<5
        in_sess = True if session=='all' else (w if session=='weekday' else (w and 7<=h<21 if session=='london_ny' else (w and 12<=h<17 if session=='ny_overlap' else (w and 0<=h<7 if session=='asia' else False))))
        if not in_sess: continue
        mi=(o.get('timeframes') or {}).get('micro') or {}; pr=mi.get('price') or {}; vo=mi.get('volatility') or {}; lv=(o.get('levels') or {}).get('prior_day') or {}
        high=_num(pr.get('high')); low=_num(pr.get('low')); close=_num(pr.get('close')); atr=_num((vo.get('atr') or {}).get('value')); atr_pct=_num((vo.get('atr') or {}).get('percentile')); vah=_num(lv.get('vah')); val=_num(lv.get('val'))
        if any(x is None for x in (high,low,close,atr,atr_pct,vah,val)) or atr<=0 or atr_pct<atr_min: continue
        ma=(o.get('timeframes') or {}).get('macro') or {}; tr=ma.get('trend') or {}; ema=tr.get('ema') or {}; e21=_num((ema.get('21') or {}).get('value')); e55=_num((ema.get('55') or {}).get('value')); pc=_num((ma.get('price') or {}).get('close'))
        if e21 is None or e55 is None: continue
        e8=_num((ema.get('8') or {}).get('value'))
        if mode=='none': bull=bear=True
        elif mode=='ma2': bull=e21>e55; bear=e21<e55
        elif mode=='ma2_px55': bull=e21>e55 and pc>e55; bear=e21<e55 and pc<e55
        elif mode=='ma3': bull=e8 is not None and e8>e21>e55; bear=e8 is not None and e8<e21<e55
        elif mode=='ma3_px55': bull=e8 is not None and e8>e21>e55 and pc>e55; bear=e8 is not None and e8<e21<e55 and pc<e55
        else: raise ValueError(mode)
        side=None
        if bull and low<=val and close>val: side='long'
        elif bear and high>=vah and close<vah: side='short'
        if side is None: continue
        rd=stop_atr*atr; entry=close; sl=entry-rd if side=='long' else entry+rd; tp=entry+target_r*rd if side=='long' else entry-target_r*rd
        out.append({'ts':int(o['ts']),'branch':'btc_pdva','side':side,'decision':{'action':'enter','side':side,'order_intent':{'order_type':'market','entry':round(entry,8),'stop_loss':round(sl,8),'take_profit':round(tp,8),'risk_pct':0.5,'reward_risk':round(target_r,4),'reward_risk_net':None,'pending_timeout_min':0},'reason':f'btc_pdva {mode} {session} atr_pct={atr_pct:.1f} {side} SL={sl:.2f} TP={tp:.2f}','reason_codes':['btc_pdva'],'evidence':{'mode':mode,'session':session,'atr_pct':atr_pct},'degraded':False,'degraded_reason':None},'risk':{'checks':{'sl_atr':True,'rr':True,'rr_net':None},'notes':[]}})
    return out

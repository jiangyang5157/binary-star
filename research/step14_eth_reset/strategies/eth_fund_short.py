"""ETH fresh funding-crowding short with EMA21/55 + px55; no EMA200; ny_overlap."""
from __future__ import annotations
from datetime import datetime, timezone
def _num(x):
    try: return float(x)
    except Exception: return None
def eth_fund_short(observations, dec_cfg, cost, pending, context=None):
    p=dec_cfg.get('params') or {}; fthr=float(p.get('funding_pct_threshold',82)); atr_min=float(p.get('min_atr_percentile',15)); stop_atr=float(p.get('atr_stop',4.0)); target_r=float(p.get('target_r',4.0)); mode=str(p.get('trend_mode','ma2_px55')); session=str(p.get('session','ny_overlap')); out=[]
    for o in observations:
        dt=datetime.fromtimestamp(int(o['ts'])/1000,tz=timezone.utc); h=dt.hour; w=dt.weekday()<5; in_sess=True if session=='all' else (w if session=='weekday' else (w and 12<=h<17 if session=='ny_overlap' else (w and 7<=h<21)))
        if not in_sess: continue
        mi=(o.get('timeframes') or {}).get('micro') or {}; pr=mi.get('price') or {}; vo=mi.get('volatility') or {}; ma=(o.get('timeframes') or {}).get('macro') or {}; tr=ma.get('trend') or {}; ema=tr.get('ema') or {}
        close=_num(pr.get('close')); atr=_num((vo.get('atr') or {}).get('value')); atr_pct=_num((vo.get('atr') or {}).get('percentile')); f_pct=_num(((o.get('positioning') or {}).get('funding_rate') or {}).get('percentile_90e')); e21=_num((ema.get('21') or {}).get('value')); e55=_num((ema.get('55') or {}).get('value')); mclose=_num((ma.get('price') or {}).get('close'))
        if any(x is None for x in (close,atr,atr_pct,f_pct,e21,e55,mclose)) or atr<=0 or atr_pct<atr_min: continue
        if mode=='ma2': bear=e21<e55
        elif mode=='ma2_px55': bear=e21<e55 and mclose<e55
        elif mode=='ma3': e8=_num((ema.get('8') or {}).get('value')); bear=e8 is not None and e8<e21<e55
        else: raise ValueError(mode)
        if not (f_pct>fthr and bear): continue
        rd=stop_atr*atr; entry=close; sl=entry+rd; tp=entry-target_r*rd
        out.append({'ts':int(o['ts']),'branch':'eth_fund_short','side':'short','decision':{'action':'enter','side':'short','order_intent':{'order_type':'market','entry':round(entry,8),'stop_loss':round(sl,8),'take_profit':round(tp,8),'risk_pct':0.5,'reward_risk':round(target_r,4),'reward_risk_net':None,'pending_timeout_min':0},'reason':f'eth_fund_short {mode} {session} f_pct={f_pct:.1f} atr_pct={atr_pct:.1f} short SL={sl:.2f} TP={tp:.2f}','reason_codes':['eth_fund_short'],'evidence':{'mode':mode,'session':session,'funding_pct':f_pct,'atr_pct':atr_pct},'degraded':False,'degraded_reason':None},'risk':{'checks':{'sl_atr':True,'rr':True,'rr_net':None},'notes':[]}})
    return out

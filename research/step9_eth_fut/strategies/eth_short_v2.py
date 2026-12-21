"""ETH futures research short variant: supports macro dnflag / micro below EMA55/200."""
from __future__ import annotations
from collections import deque
def _num(x):
    try: return float(x)
    except Exception: return None
def eth_short_v2(observations, dec_cfg, cost, pending, context=None):
    p=dec_cfg.get('params') or {}; rsi_min=float(p.get('rsi_min',60)); atr_min=float(p.get('min_atr_percentile',40)); stop_atr=float(p.get('atr_stop',2.5)); target_r=float(p.get('target_r',8)); mode=str(p.get('macro_mode','bear_stack')); below55=bool(p.get('require_below55',False)); below200=bool(p.get('require_below200',False))
    out=[]
    for o in observations:
        ma=(o.get('timeframes') or {}).get('macro') or {}; mi=(o.get('timeframes') or {}).get('micro') or {}
        tr=ma.get('trend') or {}; flags=(o.get('regime') or {}).get('flags') or {}; mo=mi.get('momentum') or {}; pr=mi.get('price') or {}; vo=mi.get('volatility') or {}; mtr=mi.get('trend') or {}
        align=str(tr.get('alignment') or ''); close=_num(pr.get('close')); atr=_num((vo.get('atr') or {}).get('value')); atr_pct=_num((vo.get('atr') or {}).get('percentile')); rsi=_num(((mo.get('rsi') or {}).get('14') or {}).get('value')); ema55=_num(((mtr.get('ema') or {}).get('55') or {}).get('value')); ema200=_num(((mtr.get('ema') or {}).get('200') or {}).get('value'))
        if any(x is None for x in (close,atr,atr_pct,rsi)) or atr<=0: continue
        if mode=='dnflag':
            if not bool(flags.get('macro_trend_down')): continue
        elif align!='bearish_stack': continue
        if rsi_min>0 and rsi<=rsi_min: continue
        if atr_pct<atr_min: continue
        if below55 and (ema55 is None or not (close<ema55)): continue
        if below200 and (ema200 is None or not (close<ema200)): continue
        rd=stop_atr*atr; sl=close+rd; tp=close-target_r*rd
        out.append({'ts':int(o['ts']),'branch':'eth_short_v2','side':'short','decision':{'action':'enter','side':'short','order_intent':{'order_type':'market','entry':round(close,8),'stop_loss':round(sl,8),'take_profit':round(tp,8),'risk_pct':0.5,'reward_risk':round(target_r,4),'reward_risk_net':None,'pending_timeout_min':0},'reason':f'eth_short_v2 {mode}; RSI {rsi:.2f}; ATRpct {atr_pct:.1f}; SL {sl:.2f}; TP {tp:.2f}','reason_codes':['eth_short_v2'],'evidence':{'macro_mode':mode,'rsi':rsi,'atr_pct':atr_pct,'rsi_min':rsi_min,'below55':below55,'below200':below200},'degraded':False,'degraded_reason':None},'risk':{'checks':{'sl_atr':True,'rr':True,'rr_net':None},'notes':[]}})
    return out

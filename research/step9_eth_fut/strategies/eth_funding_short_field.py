"""Field-based ETH funding-short research sequence (uses observation percentile_90e)."""
from __future__ import annotations
def _num(x):
    try: return float(x)
    except Exception: return None
def eth_funding_short_field(observations, dec_cfg, cost, pending, context=None):
    p=dec_cfg.get('params') or {}; thr=float(p.get('funding_pct_threshold',85.0)); atr_min=float(p.get('min_atr_percentile',60)); stop_atr=float(p.get('atr_stop',2.5)); target_r=float(p.get('target_r',8.0)); max_tp_pct=float(p.get('max_tp_pct',20.0))
    out=[]
    for o in observations:
        ma=(o.get('timeframes') or {}).get('macro') or {}; mi=(o.get('timeframes') or {}).get('micro') or {}; fr=(o.get('positioning') or {}).get('funding_rate') or {}
        align=str((ma.get('trend') or {}).get('alignment') or ''); pr=mi.get('price') or {}; vo=mi.get('volatility') or {}
        close=_num(pr.get('close')); atr=_num((vo.get('atr') or {}).get('value')); atr_pct=_num((vo.get('atr') or {}).get('percentile')); pct=_num(fr.get('percentile_90e')); last=_num(fr.get('last'))
        if pct is None or close is None or atr is None or atr_pct is None or atr<=0: continue
        if align!='bearish_stack' or pct<=thr or atr_pct<atr_min: continue
        if target_r*stop_atr*atr/close*100.0 > max_tp_pct: continue
        rd=stop_atr*atr; sl=close+rd; tp=close-target_r*rd
        out.append({'ts':int(o['ts']),'branch':'eth_funding_short_field','side':'short','decision':{'action':'enter','side':'short','order_intent':{'order_type':'market','entry':round(close,8),'stop_loss':round(sl,8),'take_profit':round(tp,8),'risk_pct':0.5,'reward_risk':round(target_r,4),'reward_risk_net':None,'pending_timeout_min':0},'reason':f'eth_funding_short_field: pct90 {pct:.2f}>{thr}; align {align}; ATRpct {atr_pct:.1f}; SL {sl:.2f}; TP {tp:.2f}','reason_codes':['eth_funding_short_field'],'evidence':{'funding_pct90':pct,'last':last,'align':align,'atr_pct':atr_pct},'degraded':False,'degraded_reason':None},'risk':{'checks':{'sl_atr':True,'rr':True,'rr_net':None},'notes':[]}})
    return out

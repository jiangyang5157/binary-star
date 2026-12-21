"""ETH spot-margin short mean-reversion/overbought candidate (Step8 research)."""
from __future__ import annotations
def _num(x):
    try: return float(x)
    except Exception: return None
def eth_short_mr(observations, dec_cfg, cost, pending, context=None):
    p=dec_cfg.get('params') or {}; rsi_min=float(p.get('rsi_min',70)); atr_min=float(p.get('min_atr_percentile',60)); stop_atr=float(p.get('atr_stop',4)); target_r=float(p.get('target_r',6))
    out=[]
    for o in observations:
        ma=(o.get('timeframes') or {}).get('macro') or {}; mi=(o.get('timeframes') or {}).get('micro') or {}
        mo=ma.get('momentum') or {}; pr=mi.get('price') or {}; vo=mi.get('volatility') or {}
        h_rsi=_num(((mo.get('rsi') or {}).get('14') or {}).get('value')); close=_num(pr.get('close')); atr=_num((vo.get('atr') or {}).get('value')); atr_pct=_num((vo.get('atr') or {}).get('percentile'))
        if any(x is None for x in (h_rsi,close,atr,atr_pct)) or atr<=0: continue
        if h_rsi<=rsi_min or atr_pct<atr_min: continue
        rd=stop_atr*atr; sl=close+rd; tp=close-target_r*rd
        out.append({'ts':int(o['ts']),'branch':'eth_short_mr','side':'short','decision':{'action':'enter','side':'short','order_intent':{'order_type':'market','entry':round(close,8),'stop_loss':round(sl,8),'take_profit':round(tp,8),'risk_pct':0.5,'reward_risk':round(target_r,4),'reward_risk_net':None,'pending_timeout_min':0},'reason':f'eth_short_mr: h_rsi14 {h_rsi:.2f}>{rsi_min}; m_atr_pct {atr_pct:.1f}>={atr_min}; close {close:.2f}; SL {sl:.2f}; TP {tp:.2f}','reason_codes':['eth_short_mr'],'evidence':{'h_rsi14':h_rsi,'m_atr_percentile':atr_pct,'atr':atr},'degraded':False,'degraded_reason':None},'risk':{'checks':{'sl_atr':True,'rr':True,'rr_net':None},'notes':[]}})
    return out

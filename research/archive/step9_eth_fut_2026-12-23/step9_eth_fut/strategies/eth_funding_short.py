"""ETH futures research short: crowded-long funding + bearish alignment + high ATR."""
from __future__ import annotations
from collections import deque
def _num(x):
    try: return float(x)
    except Exception: return None
def eth_funding_short(observations, dec_cfg, cost, pending, context=None):
    p=dec_cfg.get('params') or {}; mode=str(p.get('mode','pct90')); thr=float(p.get('threshold',85.0)); atr_min=float(p.get('min_atr_percentile',60)); stop_atr=float(p.get('atr_stop',2.5)); target_r=float(p.get('target_r',8.0)); max_tp_pct=float(p.get('max_tp_pct',20.0))
    out=[]; events=[]; seen_ts=None
    for o in observations:
        pos=(o.get('positioning') or {}).get('funding_rate') or {}
        fr=_num(pos.get('last')); fts=pos.get('last_ts')
        if fr is not None and fts is not None and fts!=seen_ts:
            events.append(fr); seen_ts=fts
        ma=(o.get('timeframes') or {}).get('macro') or {}; mi=(o.get('timeframes') or {}).get('micro') or {}
        align=str((ma.get('trend') or {}).get('alignment') or ''); pr=mi.get('price') or {}; vo=mi.get('volatility') or {}
        close=_num(pr.get('close')); atr=_num((vo.get('atr') or {}).get('value')); atr_pct=_num((vo.get('atr') or {}).get('percentile'))
        if fr is None or close is None or atr is None or atr_pct is None or atr<=0 or len(events)<90: continue
        if align!='bearish_stack' or atr_pct<atr_min: continue
        win=events[-90:]; mean=sum(win)/len(win); var=sum((x-mean)**2 for x in win)/len(win); sd=var**0.5
        pct=sum(1 for x in win if x<=fr)/len(win)*100.0; z=(fr-mean)/sd if sd>0 else 0.0
        ok = (pct>thr) if mode=='pct90' else (z>thr)
        if not ok: continue
        rd=stop_atr*atr; sl=close+rd; tp=close-target_r*rd
        # exchange PERCENT_PRICE_BY_SIDE feasibility (short TP far below entry); skip impossible TP
        if target_r*rd/close*100.0 > max_tp_pct: continue
        out.append({'ts':int(o['ts']),'branch':'eth_funding_short','side':'short','decision':{'action':'enter','side':'short','order_intent':{'order_type':'market','entry':round(close,8),'stop_loss':round(sl,8),'take_profit':round(tp,8),'risk_pct':0.5,'reward_risk':round(target_r,4),'reward_risk_net':None,'pending_timeout_min':0},'reason':f'eth_funding_short {mode} {pct:.1f}/{z:.2f}; align {align}; ATRpct {atr_pct:.1f}; SL {sl:.2f}; TP {tp:.2f}','reason_codes':['eth_funding_short'],'evidence':{'funding_rate':fr,'funding_pct90':pct,'funding_z90':z,'align':align,'atr_pct':atr_pct},'degraded':False,'degraded_reason':None},'risk':{'checks':{'sl_atr':True,'rr':True,'rr_net':None},'notes':[]}})
    return out

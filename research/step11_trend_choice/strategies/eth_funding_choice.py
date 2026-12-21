"""ETH funding-short research: EMA8/21/55 or 21/55 trend (no 200 in trend); funding/ATR/TP unchanged."""
from __future__ import annotations
from src.pipeline.strategy_decision.config import load_decision_config
from src.pipeline.strategy_decision.eth_funding_short import evaluate_eth_funding_short

def _num(x):
    try: return float(x)
    except Exception: return None

def _align(o, mode):
    ma=(o.get('timeframes') or {}).get('macro') or {}; tr=ma.get('trend') or {}; ema=tr.get('ema') or {}; c=_num((ma.get('price') or {}).get('close'))
    e8=_num((ema.get('8') or {}).get('value')); e21=_num((ema.get('21') or {}).get('value')); e55=_num((ema.get('55') or {}).get('value'))
    if any(x is None for x in (e8,e21,e55)): return 'mixed'
    if mode=='ma3': return 'bullish_stack' if e8>e21>e55 else ('bearish_stack' if e8<e21<e55 else 'mixed')
    if mode=='ma3_slope':
        s8=_num((ema.get('8') or {}).get('slope_atr')) if False else None
    return 'bullish_stack' if e21>e55 else ('bearish_stack' if e21<e55 else 'mixed')

def eth_funding_choice(observations, dec_cfg, cost, pending, context=None):
    mode=str((dec_cfg.get('params') or {}).get('trend_mode','ma3')); flat=load_decision_config('ETHUSDT'); out=[]
    for o in observations:
        align=_align(o,mode)
        if align!='bearish_stack': continue
        tr=o.setdefault('timeframes',{}).setdefault('macro',{}).setdefault('trend',{}); old=tr.get('alignment'); tr['alignment']=align
        try: r=evaluate_eth_funding_short(o,flat,flat.get('risk') or {},cost,0)
        finally: tr['alignment']=old
        if (r.get('decision') or {}).get('action')=='enter':
            out.append({'ts':int(o['ts']),'branch':r['branch'],'side':r['decision'].get('side'),'decision':r['decision'],'risk':r['risk']})
    return out

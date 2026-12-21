"""BTC trend-pullback research: EMA8/21/55 or 21/55, no 200 in trend; optional VP POC + no macro_trending.
Micro EMA200/55, RSI, limit EMA21, SL/TP/pending remain identical to production."""
from __future__ import annotations
from src.pipeline.strategy_decision.config import load_decision_config
from src.pipeline.strategy_decision.trend_pullback_limit import evaluate_trend_pullback_limit

def _num(x):
    try: return float(x)
    except Exception: return None

def _align(o, mode):
    ma=(o.get('timeframes') or {}).get('macro') or {}; tr=ma.get('trend') or {}; ema=tr.get('ema') or {}; c=_num((ma.get('price') or {}).get('close'))
    e8=_num((ema.get('8') or {}).get('value')); e21=_num((ema.get('21') or {}).get('value')); e55=_num((ema.get('55') or {}).get('value'))
    if any(x is None for x in (e8,e21,e55,c)): return 'mixed'
    if mode=='ma3': return 'bullish_stack' if e8>e21>e55 else ('bearish_stack' if e8<e21<e55 else 'mixed')
    return 'bullish_stack' if e21>e55 else ('bearish_stack' if e21<e55 else 'mixed')

def btc_trend_choice(observations, dec_cfg, cost, pending, context=None):
    p=dec_cfg.get('params') or {}; mode=str(p.get('trend_mode','ma3')); use_tr=bool(p.get('use_trending',False)); vp=str(p.get('vp_mode','poc'))
    flat=load_decision_config('BTCUSDT'); out=[]
    for o in observations:
        align=_align(o,mode)
        if align not in ('bullish_stack','bearish_stack'): continue
        mi=(o.get('timeframes') or {}).get('micro') or {}; pr=mi.get('price') or {}; close=_num(pr.get('close')); poc=_num((mi.get('vp') or {}).get('poc'))
        if vp=='poc' and poc is not None and close is not None:
            if align=='bullish_stack' and not (close>=poc): continue
            if align=='bearish_stack' and not (close<=poc): continue
        tr=o.setdefault('timeframes',{}).setdefault('macro',{}).setdefault('trend',{})
        old_align=tr.get('alignment'); tr['alignment']=align
        flags=o.setdefault('regime',{}).setdefault('flags',{})
        old_tr=flags.get('macro_trending')
        if not use_tr: flags['macro_trending']=True
        try:
            r=evaluate_trend_pullback_limit(o,flat,flat.get('risk') or {},cost,120)
        finally:
            tr['alignment']=old_align
            flags['macro_trending']=old_tr
        if (r.get('decision') or {}).get('action')=='enter':
            out.append({'ts':int(o['ts']),'branch':r['branch'],'side':r['decision'].get('side'),'decision':r['decision'],'risk':r['risk']})
    return out

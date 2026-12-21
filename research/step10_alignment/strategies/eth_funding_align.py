"""ETH funding-short research sequence with macro alignment variants (EMA200 retained)."""
from __future__ import annotations
import copy
from src.pipeline.strategy_decision.config import load_decision_config
from src.pipeline.strategy_decision.eth_funding_short import evaluate_eth_funding_short

def _num(x):
    try: return float(x)
    except Exception: return None

def _fast_align(o, mode):
    ma=(o.get('timeframes') or {}).get('macro') or {}; tr=ma.get('trend') or {}; ema=tr.get('ema') or {}; close=_num((ma.get('price') or {}).get('close'))
    e8=_num((ema.get('8') or {}).get('value')); e21=_num((ema.get('21') or {}).get('value')); e55=_num((ema.get('55') or {}).get('value')); e200=_num((ema.get('200') or {}).get('value'))
    if any(x is None for x in (e8,e21,e55,close)): return 'mixed'
    stack_bull=e8>e21>e55; stack_bear=e8<e21<e55
    if mode=='stack_only':
        return 'bullish_stack' if stack_bull else ('bearish_stack' if stack_bear else 'mixed')
    if mode=='fast':
        return 'bullish_stack' if (stack_bull and close>e55) else ('bearish_stack' if (stack_bear and close<e55) else 'mixed')
    if mode=='fast_slow':
        if e200 is None: return 'mixed'
        return 'bullish_stack' if (stack_bull and close>e200) else ('bearish_stack' if (stack_bear and close<e200) else 'mixed')
    return str(tr.get('alignment') or 'mixed')

def eth_funding_align(observations, dec_cfg, cost, pending, context=None):
    mode=str((dec_cfg.get('params') or {}).get('alignment_mode','old'))
    flat=load_decision_config('ETHUSDT')
    out=[]
    for o in observations:
        if mode!='old':
            oo=copy.deepcopy(o); oo.setdefault('timeframes',{}).setdefault('macro',{}).setdefault('trend',{})['alignment']=_fast_align(o,mode)
        else: oo=o
        r=evaluate_eth_funding_short(oo, flat, flat.get('risk') or {}, cost, 0)
        if (r.get('decision') or {}).get('action')=='enter':
            out.append({'ts':int(o['ts']),'branch':r['branch'],'side':r['decision'].get('side'),'decision':r['decision'],'risk':r['risk']})
    return out

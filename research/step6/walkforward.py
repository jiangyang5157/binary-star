#!/usr/bin/env python3
"""Expanding-window walk-forward for XAUT Trend Pullback Short (research only; lab semantics)."""
import sys
sys.path.insert(0, 'research/step6')
from lab import *
import pandas as pd

df = load(); SPLIT = pd.Timestamp('2026-09-01', tz='UTC').value // 10**6; VAL = int(pd.Timestamp('2026-11-01', tz='UTC').value // 10**6)
df['bear'] = df.h_align == 'bearish_stack'
T = lambda s: int(pd.Timestamp(s, tz='UTC').value // 10**6)

def run(atr_min, stop, tgt, below55):
    m = df.bear & (df.m_atr_percentile >= atr_min) & (df.m_close < df.m_ema21)
    if below55: m &= (df.m_close < df.m_ema55)
    x = df[m]; lim = x.m_ema21.to_numpy(); rd = stop * x.m_atr.to_numpy()
    sig = pd.DataFrame({'ts': x.ts.to_numpy(), 'side': 'short', 'sl': lim + rd, 'tp': lim - tgt * rd,
                        'limit': lim, 'pending_timeout_min': 120})
    return simulate(df, sig, timeout=288)  # 72h research horizon

def st(tr, a, b):
    if tr is None or len(tr) == 0: return {'n': 0}
    return stats(tr[(tr.entry_ts >= a) & (tr.entry_ts < b)])

folds = [('2026Q3', '2026-07-01', '2026-10-01'), ('2026Q4', '2026-10-01', '2026-12-20')]
grid = [(a, s, t, b) for a in (40, 50, 60) for s in (4.0, 5.0) for t in (10.0, 20.0) for b in (False, True)]
rows = []; all_tr = []
for name, a_s, b_s in folds:
    a, b = T(a_s), T(b_s); best = None
    for g in grid:
        tr = run(*g); s = st(tr, 0, a)
        if s['n'] < 5: continue
        if best is None or (s['net_r'], s['pf'] or 0) > best[0]: best = ((s['net_r'], s['pf'] or 0), g, s)
    if best is None:
        rows.append({'fold': name, 'chosen': None, 'train_n': 0, 'test_n': 0, 'test_net': 0}); continue
    _, g, s = best; tr = run(*g); t = st(tr, a, b); all_tr.append(tr[(tr.entry_ts >= a) & (tr.entry_ts < b)])
    rows.append({'fold': name, 'chosen': str(g), 'train_n': s['n'], 'train_net': round(s['net_r'],2), 'train_pf': round(s['pf'] or 0,2),
                 'test_n': t.get('n',0), 'test_net': round(t.get('net_r',0),2), 'test_pf': round(t.get('pf') or 0,2), 'test_win': round(t.get('win_rate',0),3)})
print(pd.DataFrame(rows).to_string(index=False))
if all_tr: print('WF-selected OOS:', fmt(stats(pd.concat(all_tr, ignore_index=True))))
print('fixed candidate per fold:')
rows2=[]; all2=[]
for name,a_s,b_s in folds:
    a,b=T(a_s),T(b_s); tr=run(50,5.0,20.0,True); t=st(tr,a,b); rows2.append({'fold':name,'n':t.get('n',0),'net':round(t.get('net_r',0),2),'pf':round(t.get('pf') or 0,2)})
    if t.get('n',0): all2.append(tr[(tr.entry_ts>=a)&(tr.entry_ts<b)])
print(pd.DataFrame(rows2).to_string(index=False))
if all2: print('fixed OOS:', fmt(stats(pd.concat(all2, ignore_index=True))))

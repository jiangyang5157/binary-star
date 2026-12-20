#!/usr/bin/env python3
"""Expanding-window walk-forward for the BTC trend-pullback-limit family (research only)."""
import sys
sys.path.insert(0, 'research/step5')
from lab import *
import pandas as pd, numpy as np
from datetime import datetime, timezone

df = load()
df['bull'] = df.h_align == 'bullish_stack'; df['bear'] = df.h_align == 'bearish_stack'

def sig(mask, side, stop, tgt):
    x = df[mask]; e = x.e_open.to_numpy(); rd = stop * x.m_atr.to_numpy()
    return pd.DataFrame({'ts': x.ts.to_numpy(), 'side': side,
                         'sl': e - rd if side == 'long' else e + rd,
                         'tp': e + tgt * rd if side == 'long' else e - tgt * rd,
                         'limit': x.m_ema21.to_numpy(), 'pending_timeout_min': 120})

def run(rsiL, rsiS, stop, tgt, trending):
    L = df.bull & (df.m_close > df.m_ema200) & (df.m_close > df.m_ema55) & (df.m_rsi14 < rsiL) & (df.m_close > df.m_ema21)
    S = df.bear & (df.m_close < df.m_ema200) & (df.m_close < df.m_ema55) & (df.m_rsi14 > rsiS) & (df.m_close < df.m_ema21)
    if trending:
        ex = df.f_macro_trending.fillna(False).astype(bool); L = L & ex; S = S & ex
    parts = []
    if L.any(): parts.append(simulate(df, sig(L, 'long', stop, tgt), timeout=288))
    if S.any(): parts.append(simulate(df, sig(S, 'short', stop, tgt), timeout=288))
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()

def ms(tr, a, b):
    if tr is None or len(tr) == 0: return {'n': 0}
    x = tr[(tr['entry_ts'] >= a) & (tr['entry_ts'] < b)] if len(tr) else tr
    return stats(x)

T = lambda s: int(pd.Timestamp(s, tz='UTC').value // 10**6)
# expanding folds: train start 2024-12-27; test quarters
folds = [
    ('2025Q3', '2025-07-01', '2025-10-01'),
    ('2025Q4', '2025-10-01', '2026-01-01'),
    ('2026Q1', '2026-01-01', '2026-04-01'),
    ('2026Q2', '2026-04-01', '2026-07-01'),
    ('2026Q3', '2026-07-01', '2026-10-01'),
    ('2026Q4', '2026-10-01', '2026-12-20'),
]
grid = []
for rsiL, rsiS in ((45,55),(48,52),(50,50),(52,48)):
    for stop in (2.5, 3.5):
        for tgt in (5.0, 6.0, 8.0):
            for trd in (False, True):
                grid.append((rsiL, rsiS, stop, tgt, trd))

rows = []
all_oos = []
for name, a_s, b_s in folds:
    a, b = T(a_s), T(b_s)
    best = None
    for g in grid:
        tr = run(*g); s = ms(tr, 0, a)  # training is everything before test start
        if s['n'] < 8: continue
        key = (s['net_r'], s['pf'] or 0)
        if best is None or key > best[0]: best = (key, g, s)
    if best is None:
        rows.append({'fold': name, 'chosen': None, 'train_n': 0, 'test_n': 0, 'test_net': 0, 'test_pf': 0}); continue
    _, g, s = best
    tr = run(*g); t = ms(tr, a, b)
    all_oos.append((g, tr, a, b))
    rows.append({'fold': name, 'chosen': str(g), 'train_n': s['n'], 'train_net': s['net_r'], 'train_pf': s['pf'],
                 'test_n': t.get('n',0), 'test_net': t.get('net_r',0), 'test_avg': t.get('avg_r',0), 'test_pf': t.get('pf'), 'test_win': t.get('win_rate')})
out = pd.DataFrame(rows)
print(out.to_string(index=False))
# aggregate test windows (dedupe by fold via selecting trades)
all_trades = []
for g, tr, a, b in all_oos:
    x = tr[(tr.entry_ts >= a) & (tr.entry_ts < b)].copy(); all_trades.append(x)
agg = pd.concat(all_trades, ignore_index=True) if all_trades else pd.DataFrame()
print('\nOOS aggregate:', fmt(stats(agg)) if len(agg) else 'none')
# fixed canonical candidate across folds
print('\nfixed candidate per fold:')
rows2=[]; all2=[]
for name,a_s,b_s in folds:
    a,b=T(a_s),T(b_s); tr=run(50,50,2.5,6.0,True); t=ms(tr,a,b)
    rows2.append({'fold':name,'n':t.get('n',0),'net':t.get('net_r',0),'pf':t.get('pf')})
    if t.get('n',0): all2.append(tr[(tr.entry_ts>=a)&(tr.entry_ts<b)])
print(pd.DataFrame(rows2).to_string(index=False))
print('fixed OOS aggregate:', fmt(stats(pd.concat(all2,ignore_index=True))) if all2 else 'none')

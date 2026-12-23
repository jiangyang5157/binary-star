import sys; sys.path.insert(0,'research/step9_eth_fut')
from lab import *
import pandas as pd, numpy as np
pd.set_option('display.width',300)
df=load(); SPLIT=pd.Timestamp('2026-09-01',tz='UTC').value//10**6; VAL=int(pd.Timestamp('2026-11-01',tz='UTC').value//10**6); FULL=10**18
def sig(mask,stop,tgt):
 x=df[mask]; e=x.e_open.to_numpy(); rd=stop*x.m_atr.to_numpy(); return pd.DataFrame({'ts':x.ts.to_numpy(),'side':'long','sl':e-rd,'tp':e+tgt*rd})
def ev(tag,tr):
 if tr is None or len(tr)<15: return None
 f=stats(tr); e=stats(tr,0,SPLIT); c=stats(tr,SPLIT,FULL); v=stats(tr,VAL,FULL)
 return {'name':tag,'n':f['n'],'net':f['net_r'],'avg':f['avg_r'],'win':f['win_rate'],'pf':f['pf'],'dd':f['max_dd_r'],'early_n':e.get('n',0),'early_net':e.get('net_r'),'cur_n':c.get('n',0),'cur_net':c.get('net_r'),'val_n':v.get('n',0),'val_net':v.get('net_r')}
rows=[]
# Long breakout: close above prior N-bar high; ATR/vol filters; optional h_align not bearish
for n in (20,40,96,192):
 prior_hi=df.m_high.rolling(n).max().shift(1)
 for atr_min in (20,40,60):
  for vol in (0,1.2,1.5):
   base=(df.m_close>prior_hi)&(df.m_atr_percentile>=atr_min)
   if vol>0: base &= df.m_vol_ratio>=vol
   for align in ('any','not_bear','bull'):
    b=base.copy()
    if align=='not_bear': b &= df.h_align!='bearish_stack'
    if align=='bull': b &= df.h_align=='bullish_stack'
    for stop in (2.5,3.5,5.0):
     for tgt in (2,3,4,6,8,12):
      r=ev(f'BRK n{n} atr{atr_min} vol{vol} {align} s{stop} t{tgt}',simulate(df,sig(b,stop,tgt)))
      if r: rows.append(r)
# Long capitulation/reversal: oversold + CLV>0.3/0.5; optional above/below VAH
for rsi in (25,30,35):
 for clv in (0.3,0.5):
  for atr_min in (20,40,60):
   base=(df.m_rsi14<rsi)&(df.m_clv>clv)&(df.m_atr_percentile>=atr_min)
   for stop in (2.5,3.5,5.0):
    for tgt in (1,1.5,2,3,4,6,8):
     r=ev(f'CAP rsi{rsi} clv{clv} atr{atr_min} s{stop} t{tgt}',simulate(df,sig(base,stop,tgt)))
     if r: rows.append(r)
# Long VP/VAL reclaim: low <= h_val and close > h_val (or m_val)
for level in ('h_val','m_val'):
 for atr_min in (20,40,60):
  base=(df.m_low<=df[level])&(df.m_close>df[level])&(df.m_atr_percentile>=atr_min)
  for stop in (2.5,3.5,5.0):
   for tgt in (1,1.5,2,3,4,6,8):
    r=ev(f'VAL {level} atr{atr_min} s{stop} t{tgt}',simulate(df,sig(base,stop,tgt)))
    if r: rows.append(r)
# Long bullish macro pullback base (exact observation h_align)
for rsi_mode in ('none','rsi>50','rsi<50','rsi>60'):
 base=df.h_align=='bullish_stack'
 if rsi_mode=='rsi>50': base &= df.m_rsi14>50
 if rsi_mode=='rsi<50': base &= df.m_rsi14<50
 if rsi_mode=='rsi>60': base &= df.m_rsi14>60
 for atr_min in (20,40,60):
  for stop in (2.5,3.5,5.0):
   for tgt in (2,3,4,6,8,12):
    r=ev(f'BULL {rsi_mode} atr{atr_min} s{stop} t{tgt}',simulate(df,sig(base&(df.m_atr_percentile>=atr_min),stop,tgt)))
    if r: rows.append(r)
x=pd.DataFrame(rows); x.to_csv('research/step9_eth_fut/data/explore_long_results.csv',index=False)
print('evaluated',len(x))
print('=== best current+val positive ==='); print(x[(x.cur_net>0)&(x.val_net>0)].sort_values('net',ascending=False).head(20).to_string(index=False))
print('\n=== best val positive ==='); print(x[x.val_net>0].sort_values('net',ascending=False).head(15).to_string(index=False))
print('\n=== best net ==='); print(x.sort_values('net',ascending=False).head(20).to_string(index=False))

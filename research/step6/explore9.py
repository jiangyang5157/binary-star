import sys; sys.path.insert(0,'research/step6')
from lab import *
import pandas as pd, numpy as np
pd.set_option('display.width',280)
df=load()
SPLIT=pd.Timestamp('2026-09-01',tz='UTC').value//10**6; VAL=int(pd.Timestamp("2026-11-01",tz="UTC").value//10**6); FULL=10**18
df['rng']=df.f_macro_trend_range.fillna(False).astype(bool); df['mix']=df.h_align=='mixed'; df['base_rng_mix']=df.rng|df.mix
for n in (20,40): df[f'hh{n}']=df.m_high.rolling(n).max().shift(1); df[f'll{n}']=df.m_low.rolling(n).min().shift(1)
def sig(mask,side,stop,tgt):
 x=df[mask]; e=x.e_open.to_numpy(); atr=x.m_atr.to_numpy(); rd=stop*atr; sl=e-rd if side=='long' else e+rd; tp=e+tgt*rd if side=='long' else e-tgt*rd
 return pd.DataFrame({'ts':x.ts.to_numpy(),'side':side,'sl':sl,'tp':tp})
def ev(tag,parts):
 parts=[p for p in parts if p is not None and len(p)]
 if not parts: return None
 tr=pd.concat(parts,ignore_index=True)
 if len(tr)<15: return None
 f=stats(tr); e=stats(tr,0,SPLIT); c=stats(tr,SPLIT,FULL); v=stats(tr,VAL,FULL)
 return {'name':tag,'n':f['n'],'net':f['net_r'],'avg':f['avg_r'],'win':f['win_rate'],'pf':f['pf'],'dd':f['max_dd_r'],'early_n':e.get('n',0),'early_net':e.get('net_r') if e.get('n') else None,'cur_n':c.get('n',0),'cur_net':c.get('net_r') if c.get('n') else None,'val_n':v.get('n',0),'val_net':v.get('net_r') if v.get('n') else None,'long_n':f.get('long',{}).get('n',0),'long_net':f.get('long',{}).get('net_r'),'short_n':f.get('short',{}).get('n',0),'short_net':f.get('short',{}).get('net_r')}
rows=[]
def add(tag,L,S,stop,tgt):
 r=ev(tag,[simulate(df,sig(L,'long',stop,tgt)),simulate(df,sig(S,'short',stop,tgt))]);
 if r: rows.append(r)
# PD high/low sweep-reclaim (macro range/mix or all)
for base_name,base in [('all',pd.Series(True,index=df.index)),('rng',df.rng),('mix',df.mix),('rng_mix',df.base_rng_mix)]:
 for touch in (0.0,0.1,0.25):
  L=base&(df.m_low<=df.pd_low+touch*df.m_atr)&(df.m_close>df.pd_low)&(df.m_close<df.pd_high)
  S=base&(df.m_high>=df.pd_high-touch*df.m_atr)&(df.m_close<df.pd_high)&(df.m_close>df.pd_low)
  for stop in (0.75,1.0,1.5,2.0,2.5):
   for tgt in (0.4,0.6,0.8,1.0,1.5,2.0):
    add(f'PDS {base_name} touch{touch} s{stop} t{tgt}',L,S,stop,tgt)
# rolling swing high/low sweep-reclaim
for base_name,base in [('all',pd.Series(True,index=df.index)),('rng_mix',df.base_rng_mix)]:
 for n in (20,40):
  for touch in (0.0,0.25):
   L=base&(df.m_low<=df[f'll{n}']+touch*df.m_atr)&(df.m_close>df[f'll{n}'])
   S=base&(df.m_high>=df[f'hh{n}']-touch*df.m_atr)&(df.m_close<df[f'hh{n}'])
   for stop in (0.75,1.0,1.5,2.0,2.5):
    for tgt in (0.4,0.6,0.8,1.0,1.5,2.0):
     add(f'SWP {base_name} n{n} touch{touch} s{stop} t{tgt}',L,S,stop,tgt)
# VWAP fade (6h/24h dist)
for vname in ('m_vwap6_dist_atr','m_vwap24_dist_atr'):
 for base_name,base in [('all',pd.Series(True,index=df.index)),('rng_mix',df.base_rng_mix)]:
  for k in (1.0,1.5,2.0,2.5):
   for stop in (1.0,1.5,2.0,2.5):
    for tgt in (0.4,0.6,0.8,1.0,1.5):
     L=base&(df[vname]<-k); S=base&(df[vname]>k)
     add(f'VWAP {vname} {base_name} k{k} s{stop} t{tgt}',L,S,stop,tgt)
# CVD divergence: price up/down but flow opposite; extremes
for base_name,base in [('all',pd.Series(True,index=df.index)),('rng_mix',df.base_rng_mix)]:
 for cvdthr in (-0.05,-0.1,0.05,0.1):
  for stop in (1.0,1.5,2.0,2.5):
   for tgt in (0.4,0.6,0.8,1.0,1.5):
    # price strength (close-high position >.7) with bearish cvd
    L=base&(df.m_clv>0.7)&(df.m_cvd_ratio8<cvdthr); S=base&(df.m_clv<0.3)&(df.m_cvd_ratio8>-cvdthr)
    add(f'CVD {base_name} clv/.7 cvdthr{cvdthr} s{stop} t{tgt}',L,S,stop,tgt)
# wick rejection + PD / VWAP location
for base_name,base in [('all',pd.Series(True,index=df.index)),('rng_mix',df.base_rng_mix)]:
 for wk in (0.3,0.4,0.5,0.6):
  for stop in (1.0,1.5,2.0):
   for tgt in (0.4,0.6,0.8,1.0,1.5):
    L=base&(df.m_lower_wick>=wk)&(df.m_close>df.m_open); S=base&(df.m_upper_wick>=wk)&(df.m_close<df.m_open)
    add(f'WICK {base_name} wk{wk} s{stop} t{tgt}',L,S,stop,tgt)
x=pd.DataFrame(rows); x.to_csv('research/step6/data/explore9_results.csv',index=False)
print('evaluated',len(x)); print('positive',(x.net>0).sum())
print(x[x.n>=20].sort_values('net',ascending=False).head(30).to_string(index=False))

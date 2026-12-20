import sys; sys.path.insert(0,'research/step5')
from lab import *
import pandas as pd, numpy as np
pd.set_option('display.width',260)
df=load()
SPLIT=pd.Timestamp('2025-12-24',tz='UTC').value//10**6; VAL=1792108800000; FULL=10**18
df['bull']=df.h_align=='bullish_stack'; df['bear']=df.h_align=='bearish_stack'
def sig(mask,side,stop,tgt):
 x=df[mask]; e=x.e_open.to_numpy(); rdist=stop*x.m_atr.to_numpy(); sl=e-rdist if side=='long' else e+rdist; tp=e+tgt*rdist if side=='long' else e-tgt*rdist
 return pd.DataFrame({'ts':x.ts.to_numpy(),'side':side,'sl':sl,'tp':tp,'limit':x.m_ema21.to_numpy(),'pending_timeout_min':120})
def ev(tag,L,S,stop,tgt):
 parts=[simulate(df,sig(L,'long',stop,tgt)),simulate(df,sig(S,'short',stop,tgt))]
 tr=pd.concat(parts,ignore_index=True)
 if len(tr)<15: return None
 f=stats(tr); e=stats(tr,0,SPLIT); c=stats(tr,SPLIT,FULL); v=stats(tr,VAL,FULL)
 return {'name':tag,'n':f['n'],'net':f['net_r'],'avg':f['avg_r'],'win':f['win_rate'],'pf':f['pf'],'dd':f['max_dd_r'],'early_n':e.get('n',0),'early_net':e.get('net_r') if e.get('n') else None,'cur_n':c.get('n',0),'cur_net':c.get('net_r') if c.get('n') else None,'val_n':v.get('n',0),'val_net':v.get('net_r') if v.get('n') else None,'long_n':f.get('long',{}).get('n',0),'long_net':f.get('long',{}).get('net_r'),'short_n':f.get('short',{}).get('n',0),'short_net':f.get('short',{}).get('net_r')}
rows=[]
for rsiL,rsiS in [(50,50),(45,55),(48,52),(52,48)]:
 for min_adx in (0,18,20,22,25):
  for min_er in (0,0.1,0.2):
   L=df.bull&(df.m_close>df.m_ema200)&(df.m_close>df.m_ema55)&(df.m_rsi14<rsiL)&(df.m_close>df.m_ema21)&(df.h_adx>=min_adx)&(df.h_er>=min_er)
   S=df.bear&(df.m_close<df.m_ema200)&(df.m_close<df.m_ema55)&(df.m_rsi14>rsiS)&(df.m_close<df.m_ema21)&(df.h_adx>=min_adx)&(df.h_er>=min_er)
   for stop,tgt in [(2.5,6),(2.5,5),(3.0,5),(3.5,5),(3.5,6),(4.0,5),(4.0,6),(2.5,8)]:
    r=ev(f'TPL rsi{rsiL}/{rsiS} adx>={min_adx} er>={min_er} s{stop} t{tgt}',L,S,stop,tgt)
    if r: rows.append(r)
# require macro_trend_strong / trending / flow, and maybe micro adx/vol
for extra_name, extra_fn in [('trending',lambda df: df.f_macro_trending.fillna(False).astype(bool)),('strong',lambda df: df.f_macro_trend_strong.fillna(False).astype(bool)),('not_squeeze',lambda df: ~df.f_macro_squeeze.fillna(False).astype(bool)),('expanding',lambda df: df.f_macro_expanding.fillna(False).astype(bool)),('bullflow',lambda df: df.f_macro_bull_flow.fillna(False).astype(bool)),('bearflow',lambda df: df.f_macro_bear_flow.fillna(False).astype(bool))]:
 ex=extra_fn(df)
 for stop,tgt in [(2.5,6),(3.0,5),(4.0,5)]:
  if extra_name in ('bullflow','bearflow'):
   L=df.bull&ex&(df.m_close>df.m_ema200)&(df.m_close>df.m_ema55)&(df.m_rsi14<50)&(df.m_close>df.m_ema21)
   S=df.bear&ex&(df.m_close<df.m_ema200)&(df.m_close<df.m_ema55)&(df.m_rsi14>50)&(df.m_close<df.m_ema21)
  else:
   L=ex&df.bull&(df.m_close>df.m_ema200)&(df.m_close>df.m_ema55)&(df.m_rsi14<50)&(df.m_close>df.m_ema21)
   S=ex&df.bear&(df.m_close<df.m_ema200)&(df.m_close<df.m_ema55)&(df.m_rsi14>50)&(df.m_close<df.m_ema21)
  r=ev(f'TPLF {extra_name} s{stop} t{tgt}',L,S,stop,tgt)
  if r: rows.append(r)
x=pd.DataFrame(rows); x.to_csv('research/step5/data/explore6_results.csv',index=False)
print('evaluated',len(x))
print('\n=== by net (n>=20) ==='); print(x[x.n>=20].sort_values('net',ascending=False).head(25).to_string(index=False))
print('\n=== by val net (n>=20, val_n>=4) ==='); print(x[(x.n>=20)&(x.val_n>=4)].sort_values('val_net',ascending=False).head(20).to_string(index=False))

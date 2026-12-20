import sys; sys.path.insert(0,'research/step6')
from lab import *
import pandas as pd, numpy as np
df=load(); SPLIT=pd.Timestamp('2026-09-01',tz='UTC').value//10**6; VAL=int(pd.Timestamp('2026-11-01',tz='UTC').value//10**6); FULL=10**18
df['bull']=df.h_align=='bullish_stack'; df['up']=df.f_macro_trend_up.fillna(False).astype(bool); df['strong']=df.f_macro_trend_strong.fillna(False).astype(bool); df['trending']=df.f_macro_trending.fillna(False).astype(bool); df['bullflow']=df.f_macro_bull_flow.fillna(False).astype(bool)
def sig(mask,side,stop,tgt,lim=False):
 x=df[mask]; e=x.e_open.to_numpy(); limarr=x.m_ema21.to_numpy() if lim else e; rd=stop*x.m_atr.to_numpy()
 d={'ts':x.ts.to_numpy(),'side':side,'sl':limarr-rd if side=='long' else limarr+rd,'tp':limarr+tgt*rd if side=='long' else limarr-tgt*rd}
 if lim: d.update({'limit':limarr,'pending_timeout_min':120})
 return pd.DataFrame(d)
def ev(tag,L,stop,tgt,lim,T):
 tr=simulate(df,sig(L,'long',stop,tgt,lim),timeout=T*4)
 if len(tr)<15: return None
 f=stats(tr); e=stats(tr,0,SPLIT); c=stats(tr,SPLIT,FULL); v=stats(tr,VAL,FULL)
 return {'name':tag,'n':f['n'],'net':f['net_r'],'avg':f['avg_r'],'win':f['win_rate'],'pf':f['pf'],'dd':f['max_dd_r'],'early_net':e.get('net_r'),'cur_net':c.get('net_r'),'val_n':v.get('n',0),'val_net':v.get('net_r')}
rows=[]
for bn,b in [('strong',df.strong),('trending',df.trending),('bullflow',df.bullflow),('strong_or_trending',df.strong|df.trending)]:
 for micro_name,micro in [('above200_55',(df.m_close>df.m_ema200)&(df.m_close>df.m_ema55)),('above55',df.m_close>df.m_ema55),('none',pd.Series(True,index=df.index))]:
  for atr_min in (0,40,50,60):
   for stop in (3,4,5):
    for tgt in (4,6,10,20):
     for lim in (False,True):
      L=b&micro&(df.m_atr_percentile>=atr_min)
      if lim: L=L&(df.m_close>df.m_ema21)
      for T in (48,72):
       r=ev(f'LS {bn} {micro_name} atr>={atr_min} s{stop} t{tgt} {"lim" if lim else "mkt"} T{T}',L,stop,tgt,lim,T)
       if r: rows.append(r)
x=pd.DataFrame(rows); x.to_csv('research/step6/data/explore_long_strong_results.csv',index=False)
print('evaluated',len(x),'positive',(x.net>0).sum()); print(x.sort_values('net',ascending=False).head(25).to_string(index=False))

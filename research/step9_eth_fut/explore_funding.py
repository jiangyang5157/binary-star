import sys; sys.path.insert(0,'research/step9_eth_fut')
from lab import simulate, stats
import pandas as pd, numpy as np
pd.set_option('display.width',300)
df=pd.read_pickle('research/step9_eth_fut/data/eth_fut_funding_features.pkl').sort_values('ts').reset_index(drop=True)
SPLIT=pd.Timestamp('2026-09-01',tz='UTC').value//10**6; VAL=int(pd.Timestamp('2026-11-01',tz='UTC').value//10**6); FULL=10**18
def sig(mask,side,stop,tgt):
 x=df[mask]; e=x.e_open.to_numpy(); rd=stop*x.m_atr.to_numpy(); return pd.DataFrame({'ts':x.ts.to_numpy(),'side':side,'sl':e-rd if side=='long' else e+rd,'tp':e+tgt*rd if side=='long' else e-tgt*rd})
def ev(tag,tr):
 if tr is None or len(tr)<15: return None
 f=stats(tr); e=stats(tr,0,SPLIT); c=stats(tr,SPLIT,FULL); v=stats(tr,VAL,FULL)
 return {'name':tag,'n':f['n'],'net':f['net_r'],'avg':f['avg_r'],'win':f['win_rate'],'pf':f['pf'],'dd':f['max_dd_r'],'early_net':e.get('net_r'),'cur_net':c.get('net_r'),'val_net':v.get('net_r')}
rows=[]
for side in ('short','long'):
 for fname,fb in [('fr_hi',df.f_high),('fr_lo',df.f_low),('fr_pos',df.funding_rate>0),('fr_neg',df.funding_rate<0),('z90_hi',df.f_z90>1),('z90_lo',df.f_z90<-1),('pct90_hi',df.f_pct90>85),('pct90_lo',df.f_pct90<15),('all',pd.Series(True,index=df.index))]:
  for atr in (20,40,60):
   base=fb&(df.m_atr_percentile>=atr)
   # optional trend/RSI variants
   for extra,eb in [('none',pd.Series(True,index=df.index)),('rsiover',df.m_rsi14>65 if side=='short' else df.m_rsi14<35),('rsitrend',df.m_rsi14>50 if side=='short' else df.m_rsi14<50),('align',df.h_align==('bearish_stack' if side=='short' else 'bullish_stack'))]:
    b=base&eb
    for stop in (2.5,4.0,5.0):
     for tgt in (2,4,6,8):
      r=ev(f'{side} {fname} atr{atr} {extra} s{stop} t{tgt}',simulate(df,sig(b,side,stop,tgt),timeout=10**9))
      if r: rows.append(r)
x=pd.DataFrame(rows); x.to_csv('research/step9_eth_fut/data/explore_funding_results.csv',index=False)
print('evaluated',len(x));
for side in ('short','long'):
 y=x[x.name.str.startswith(side)].sort_values('net',ascending=False).head(15); print('\n===',side,'top==='); print(y.to_string(index=False))

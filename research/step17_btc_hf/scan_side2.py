import sys; sys.path.insert(0,'research/step5')
from lab import load, simulate, stats
import pandas as pd, numpy as np
pd.set_option('display.width',360)
df=load(); FULL=10**18; SPLIT=int(pd.Timestamp('2026-09-01',tz='UTC').value//10**6); VAL=int(pd.Timestamp('2026-11-01',tz='UTC').value//10**6)
def sess(name):
 h=df.hour; w=df.dow<5
 return {'all':pd.Series(True,index=df.index),'weekday':w,'london_ny':w&(h>=7)&(h<21),'ny_overlap':w&(h>=12)&(h<17),'asia':w&(h>=0)&(h<7)}[name]
def trend(mode):
 e8,e21,e55=df.h_ema8,df.h_ema21,df.h_ema55; c=df.h_close; s8,s21,s55=df.h_ema8_slope,df.h_ema21_slope,df.h_ema55_slope
 if mode=='none': return pd.Series(True,index=df.index),pd.Series(True,index=df.index)
 if mode=='ma2': return e21>e55,e21<e55
 if mode=='ma2_px55': return (e21>e55)&(c>e55),(e21<e55)&(c<e55)
 if mode=='ma3_slope': return (e8>e21)&(e21>e55)&(s8>0)&(s21>0)&(s55>0),(e8<e21)&(e21<e55)&(s8<0)&(s21<0)&(s55<0)
def mk(mask,side,stop,tgt):
 q=df[mask]; e=q.e_open.to_numpy(); rd=stop*q.m_atr.to_numpy(); return pd.DataFrame({'ts':q.ts.to_numpy(),'side':side,'sl':e-rd if side=='long' else e+rd,'tp':e+tgt*rd if side=='long' else e-tgt*rd})
def met(tr,lo=0,hi=FULL):
 if len(tr)==0: return {'n':0}
 r=tr[(tr.entry_ts>=lo)&(tr.entry_ts<hi)]
 if len(r)==0: return {'n':0}
 s=stats(r); return {'n':s['n'],'net':round(s['net_r'],3),'avg':round(s['avg_r'],4),'pf':round(s['pf'],3) if s.get('pf') is not None else 0,'dd':round(s['max_dd_r'],3)}
rows=[]
def add(fam,cfg,mask,side,stop,tgt):
 tr=simulate(df,mk(mask,side,stop,tgt),timeout=10**9)
 if len(tr)<100: return
 f=met(tr); e=met(tr,0,SPLIT); c=met(tr,SPLIT,FULL); v=met(tr,VAL,FULL)
 rows.append({**cfg,'family':fam,'side':side,'n':f['n'],'net':f['net'],'avg':f['avg'],'pf':f['pf'],'dd':f['dd'],'early_net':e.get('net',0),'cur_net':c.get('net',0),'val_net':v.get('net',0)})
# shorter lookback breakout, standalone; include trend modes and sessions
for mode in ('none','ma2','ma2_px55','ma3_slope'):
 bull,bear=trend(mode)
 for sn in ('all','weekday','london_ny','ny_overlap','asia'):
  ss=sess(sn)
  for n in (8,12,16,24):
   hi=df.m_high.rolling(n).max().shift(1); lo=df.m_low.rolling(n).min().shift(1)
   for atr in (20,40,60):
    bl=bull&ss&(df.m_close>hi)&(df.m_atr_percentile>=atr); bs=bear&ss&(df.m_close<lo)&(df.m_atr_percentile>=atr)
    for stop,tgt in ((2,3),(3,4)):
     add('BRK',{'mode':mode,'session':sn,'lookback':n,'atr_min':atr,'stop':stop,'tgt':tgt},bl,'long',stop,tgt)
     add('BRK',{'mode':mode,'session':sn,'lookback':n,'atr_min':atr,'stop':stop,'tgt':tgt},bs,'short',stop,tgt)
x=pd.DataFrame(rows); x.to_csv('research/step17_btc_hf/scan_side2.csv',index=False); print('configs',len(x))
for side in ('long','short'):
 y=x[(x.side==side)&(x.n>=180)].sort_values('net',ascending=False)
 print('\n===',side,'n>=180, n<=300 top net ==='); print(y[y.n<=300].head(20)[['family','mode','session','lookback','atr_min','stop','tgt','n','net','avg','pf','dd','early_net','cur_net','val_net']].to_string(index=False))
 print('\n===',side,'n>=180 top avg with net>0 ==='); z=y[y.net>0].sort_values('avg',ascending=False); print(z.head(12)[['family','mode','session','lookback','atr_min','stop','tgt','n','net','avg','pf','dd','early_net','cur_net','val_net']].to_string(index=False))

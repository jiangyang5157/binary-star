import sys; sys.path.insert(0,'research/step9_eth_fut')
from lab import simulate, stats
import pandas as pd, numpy as np
pd.set_option('display.width',300)
df=pd.read_pickle('research/step9_eth_fut/data/eth_fut_long_features.pkl').sort_values('ts').reset_index(drop=True)
FULL=10**18; SPLIT=pd.Timestamp('2026-09-01',tz='UTC').value//10**6; VAL=int(pd.Timestamp('2026-11-01',tz='UTC').value//10**6)
def trend(mode):
 e8,e21,e55=df.h_ema8,df.h_ema21,df.h_ema55; c=df.h_close
 if mode=='ma2': return e21>e55
 if mode=='ma2_px55': return (e21>e55)&(c>e55)
 if mode=='ma3': return (e8>e21)&(e21>e55)
 if mode=='ma3_px55': return (e8>e21)&(e21>e55)&(c>e55)
 if mode=='none': return pd.Series(True,index=df.index)
def sess(name):
 h=df.hour; w=df.dow<5
 return {'all':pd.Series(True,index=df.index),'weekday':w,'london_ny':w&(h>=7)&(h<21),'ny_overlap':w&(h>=12)&(h<17),'asia':w&(h>=0)&(h<7)}[name]
def mk(mask,stop,tgt,limit=None):
 q=df[mask]; e=q.e_open.to_numpy() if limit is None else q.m_ema21.to_numpy(); rd=stop*q.m_atr.to_numpy(); d={'ts':q.ts.to_numpy(),'side':'long','sl':e-rd,'tp':e+tgt*rd}
 if limit is not None: d.update({'limit':e,'pending_timeout_min':120})
 return pd.DataFrame(d)
def met(tr,lo=0,hi=FULL):
 if len(tr)==0 or 'entry_ts' not in tr.columns: return {'n':0}
 r=tr[(tr.entry_ts>=lo)&(tr.entry_ts<hi)]
 if len(r)==0: return {'n':0}
 s=stats(r); return {'n':s['n'],'net':s['net_r'],'pf':s['pf'],'dd':s['max_dd_r']}
rows=[]
# BRK
for mode in ('ma2','ma2_px55','ma3','ma3_px55'):
 b=trend(mode)
 for sn in ('all','weekday','london_ny','ny_overlap','asia'):
  ss=sess(sn)
  for n in (20,40,96):
   hi=df.m_high.rolling(n).max().shift(1)
   for atr in (40,60):
    for stop,tgt in ((2,3),(3,4),(4,6)):
     sig=mk(b&ss&(df.m_close>hi)&(df.m_atr_percentile>=atr),stop,tgt); tr=simulate(df,sig,timeout=10**9); f=met(tr); e=met(tr,0,SPLIT); c=met(tr,SPLIT,FULL); v=met(tr,VAL,FULL)
     if f.get('n',0)>=30: rows.append({'family':'BRK','mode':mode,'session':sn,'lookback':n,'atr':atr,'stop':stop,'tgt':tgt,'n':f['n'],'net':f['net'],'pf':f['pf'],'dd':f['dd'],'early_net':e.get('net',0),'cur_net':c.get('net',0),'val_net':v.get('net',0),'val_n':v.get('n',0)})
# PB
for mode in ('ma2','ma2_px55','ma3','ma3_px55'):
 b=trend(mode)
 for sn in ('all','weekday','london_ny','ny_overlap','asia'):
  ss=sess(sn)
  for atr in (40,60):
   for rsi in (50,55):
    bl=b&ss&(df.m_atr_percentile>=atr)&(df.m_rsi14<rsi)&(df.m_close>df.m_ema21)
    for stop,tgt in ((2,3),(3,4),(4,6)):
     tr=simulate(df,mk(bl,stop,tgt,limit='e21'),timeout=10**9); f=met(tr); e=met(tr,0,SPLIT); c=met(tr,SPLIT,FULL); v=met(tr,VAL,FULL)
     if f.get('n',0)>=30: rows.append({'family':'PB','mode':mode,'session':sn,'lookback':None,'atr':atr,'rsi':rsi,'stop':stop,'tgt':tgt,'n':f['n'],'net':f['net'],'pf':f['pf'],'dd':f['dd'],'early_net':e.get('net',0),'cur_net':c.get('net',0),'val_net':v.get('net',0),'val_n':v.get('n',0)})
# capitulation long
for mode in ('none','bear21_55','bull21_55'):
 reg=pd.Series(True,index=df.index) if mode=='none' else ((df.h_ema21<df.h_ema55) if mode=='bear21_55' else (df.h_ema21>df.h_ema55))
 for sn in ('all','weekday','london_ny','ny_overlap','asia'):
  ss=sess(sn)
  for atr in (40,60):
   for rsi in (30,35):
    for clv in (0.3,0.5):
     b=reg&ss&(df.m_atr_percentile>=atr)&(df.m_rsi14<rsi)&(df.m_clv>clv)
     for stop,tgt in ((2.5,2),(3.5,3),(5,4)):
      tr=simulate(df,mk(b,stop,tgt),timeout=10**9); f=met(tr); e=met(tr,0,SPLIT); c=met(tr,SPLIT,FULL); v=met(tr,VAL,FULL)
      if f.get('n',0)>=30: rows.append({'family':'CAP','mode':mode,'session':sn,'lookback':None,'atr':atr,'rsi':rsi,'clv':clv,'stop':stop,'tgt':tgt,'n':f['n'],'net':f['net'],'pf':f['pf'],'dd':f['dd'],'early_net':e.get('net',0),'cur_net':c.get('net',0),'val_net':v.get('net',0),'val_n':v.get('n',0)})
x=pd.DataFrame(rows); x.to_csv('research/step14_eth_reset/long_history_results.csv',index=False); print('rows',len(x));
for fam in ('BRK','PB','CAP'):
 y=x[x.family==fam].sort_values('net',ascending=False).head(10); print('\n===',fam,'==='); print(y.to_string(index=False))

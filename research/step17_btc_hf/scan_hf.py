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
 raise ValueError(mode)
def mk(mask,side,stop,tgt):
 q=df[mask]; e=q.e_open.to_numpy(); rd=stop*q.m_atr.to_numpy(); return pd.DataFrame({'ts':q.ts.to_numpy(),'side':side,'sl':e-rd if side=='long' else e+rd,'tp':e+tgt*rd if side=='long' else e-tgt*rd})
def met(tr,lo=0,hi=FULL,side=None):
 if tr is None or len(tr)==0 or 'entry_ts' not in tr.columns: return {'n':0}
 r=tr[(tr.entry_ts>=lo)&(tr.entry_ts<hi)]
 if side is not None: r=r[r.side==side]
 if len(r)==0: return {'n':0}
 s=stats(r); return {'n':s['n'],'net':s['net_r'],'avg':s['avg_r'],'win':s['win_rate'],'pf':s['pf'],'dd':s['max_dd_r']}
def add(rows,fam,cfg,tr):
 f=met(tr); e=met(tr,0,SPLIT); c=met(tr,SPLIT,FULL); v=met(tr,VAL,FULL); l=met(tr,side='long'); s=met(tr,side='short')
 rows.append({**cfg,'family':fam,'n':f.get('n',0),'net':round(f.get('net',0),3),'avg':round(f.get('avg',0),4),'win':round(f.get('win',0),3),'pf':round(f.get('pf',0) or 0,3),'dd':round(f.get('dd',0),3),'early_net':round(e.get('net',0),2),'cur_net':round(c.get('net',0),2),'val_net':round(v.get('net',0),2),'long_n':l.get('n',0),'long_net':round(l.get('net',0),2),'short_n':s.get('n',0),'short_net':round(s.get('net',0),2)})
rows=[]
# A: low-threshold, no-trend/trend breakout; deliberately high-frequency
for mode in ('none','ma2_px55','ma3_slope'):
 bull,bear=trend(mode)
 for sn in ('all','weekday','london_ny','ny_overlap','asia'):
  ss=sess(sn)
  for n in (8,16,24,48):
   hi=df.m_high.rolling(n).max().shift(1); lo=df.m_low.rolling(n).min().shift(1)
   for atr in (0,20,40):
    for vr in (0,1.2):
     bl=bull&ss&(df.m_close>hi)&(df.m_atr_percentile>=atr); bs=bear&ss&(df.m_close<lo)&(df.m_atr_percentile>=atr)
     if vr: bl&=df.m_vol_ratio>=vr; bs&=df.m_vol_ratio>=vr
     for stop,tgt in ((1.5,1.5),(2,2),(2,3),(3,4)):
      tr=simulate(df,pd.concat([mk(bl,'long',stop,tgt),mk(bs,'short',stop,tgt)],ignore_index=True),timeout=10**9)
      if len(tr)>=80: add(rows,'BRK',{'mode':mode,'session':sn,'lookback':n,'atr_min':atr,'vol_ratio':vr,'stop':stop,'tgt':tgt},tr)
# B: VWAP reversion (distance in ATR)
for sn in ('all','weekday','london_ny','ny_overlap','asia'):
 ss=sess(sn)
 for x in (1.0,1.5,2.0,2.5):
  bl=ss&(df.m_vwap24_dist_atr < -x); bs=ss&(df.m_vwap24_dist_atr > x)
  for stop,tgt in ((1.5,1.5),(2,2),(2.5,2),(3,3)):
   tr=simulate(df,pd.concat([mk(bl,'long',stop,tgt),mk(bs,'short',stop,tgt)],ignore_index=True),timeout=10**9)
   if len(tr)>=80: add(rows,'VWAP',{'session':sn,'dist':x,'stop':stop,'tgt':tgt},tr)
# C: EMA21 distance reversion
for sn in ('all','weekday','london_ny','ny_overlap','asia'):
 ss=sess(sn)
 for x in (0.75,1.0,1.25,1.5):
  bl=ss&(df.m_ema21_dist_atr < -x); bs=ss&(df.m_ema21_dist_atr > x)
  for stop,tgt in ((1.5,1.5),(2,2),(2.5,2),(3,3)):
   tr=simulate(df,pd.concat([mk(bl,'long',stop,tgt),mk(bs,'short',stop,tgt)],ignore_index=True),timeout=10**9)
   if len(tr)>=80: add(rows,'EMAREV',{'session':sn,'dist':x,'stop':stop,'tgt':tgt},tr)
x=pd.DataFrame(rows); x.to_csv('research/step17_btc_hf/scan_hf.csv',index=False)
print('configs',len(x))
for fam in x.family.unique():
 y=x[(x.family==fam)&(x.n>=180)].sort_values('net',ascending=False).head(12)
 print('\n===',fam,'n>=180 top==='); print(y[['mode','session','lookback','atr_min','vol_ratio','dist','stop','tgt','n','net','avg','pf','dd','long_n','long_net','short_n','short_net','val_net']].to_string(index=False) if len(y) else 'none')
 print('\n---',fam,'all top net (n>=80) ---'); print(x[x.family==fam].sort_values('net',ascending=False).head(8)[['mode','session','lookback','atr_min','vol_ratio','dist','stop','tgt','n','net','avg','pf','dd','long_n','long_net','short_n','short_net']].to_string(index=False))

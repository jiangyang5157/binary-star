import sys; sys.path.insert(0,'research/step8_eth'); sys.path.insert(0,'research/step6')
from lab_raw import *
import pandas as pd, numpy as np
pd.set_option('display.width',260)
df=load()
print('n',len(df),df.ts.min(),df.ts.max(),'ret%',round((df.m_close.iloc[-1]/df.m_close.iloc[0]-1)*100,1),'ATR%',round(df.m_atr_pct.median(),3))
rows=[]
def ev(name,tr):
    if tr is None or len(tr)<10:return
    s=stats(tr); rows.append({'name':name,'n':s['n'],'net':s['net_r'],'avg':s['avg_r'],'win':s['win_rate'],'pf':s['pf'],'dd':s['max_dd_r'],'long_net':s.get('long',{}).get('net_r'),'short_net':s.get('short',{}).get('net_r')})
# Trend short/long; market & limit; ATR filters; stops/targets
for side in ('short','long'):
 for micro in ('ema21','ema55'):
  for atr_min in (20,40,50,60):
   for rsi_filter in ('none','rsi50'):
    for stop in (2.5,3.5,5.0):
     for tgt in (4,6,8,20):
      base=(df.m_atr_percentile>=atr_min)
      if side=='short':
       base &= (df.m_ema21<df.m_ema55)&(df.m_ema55<df.m_ema200)
       base &= df.m_close<df[f'm_{micro}']
       if rsi_filter=='rsi50': base &= df.m_rsi14>50
      else:
       base &= (df.m_ema21>df.m_ema55)&(df.m_ema55>df.m_ema200)
       base &= df.m_close>df[f'm_{micro}']
       if rsi_filter=='rsi50': base &= df.m_rsi14<50
      for lim in (None,'ema21'):
       tr=sim(df,base,side,stop,tgt,limit=lim,timeout=10**9)
       ev(f'TR {side} {micro} atr{atr_min} {rsi_filter} s{stop} t{tgt} {"lim" if lim else "mkt"}',tr)
x=pd.DataFrame(rows).sort_values('net',ascending=False)
x.to_csv('research/step8_eth/data/raw_trend_results.csv',index=False)
print('=== top trend net ==='); print(x.head(25).to_string(index=False))
# MR: RSI, VWAP distance, prior day high/low sweeps; ATR filters; stops/targets
rows=[]
for side in ('long','short'):
 for fam in ('rsi','vwap','pd_highlow'):
  for atr_min in (20,40,50):
   for thr in ((25,30,35) if fam=='rsi' else ((1.5,2.0,3.0) if fam=='vwap' else (0,))):
    for stop in (2.5,3.5,5.0):
     for tgt in (1,1.5,2,3,4):
      base=(df.m_atr_percentile>=atr_min)
      if fam=='rsi':
       base &= (df.m_rsi14<thr) if side=='long' else (df.m_rsi14>100-thr)
      elif fam=='vwap':
       base &= (df.m_vwap24_dist_atr<-thr) if side=='long' else (df.m_vwap24_dist_atr>thr)
      else:
       if side=='long': base &= (df.m_low<df.pd_low)&(df.m_close>df.pd_low)
       else: base &= (df.m_high>df.pd_high)&(df.m_close<df.pd_high)
      tr=sim(df,base,side,stop,tgt,limit=None,timeout=10**9)
      ev(f'MR {side} {fam} thr{thr} atr{atr_min} s{stop} t{tgt}',tr)
x=pd.DataFrame(rows).sort_values('net',ascending=False)
x.to_csv('research/step8_eth/data/raw_mr_results.csv',index=False)
print('\n=== top MR net ==='); print(x.head(25).to_string(index=False))

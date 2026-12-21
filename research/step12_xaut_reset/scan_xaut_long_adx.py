import sys; sys.path.insert(0,'research/step6')
from lab import load, simulate, stats
import pandas as pd, numpy as np
pd.set_option('display.width',320)
df=load(); FULL=10**18; SPLIT=pd.Timestamp('2026-09-01',tz='UTC').value//10**6; VAL=int(pd.Timestamp('2026-11-01',tz='UTC').value//10**6)
def sess(name):
 w=df.dow<5; h=df.hour
 return {'all':pd.Series(True,index=df.index),'weekday':w,'london_ny':w&(h>=7)&(h<21),'ny_overlap':w&(h>=12)&(h<17)}[name]
def met(tr,lo=0,hi=FULL):
 if len(tr)==0 or 'entry_ts' not in tr.columns: return {'n':0}
 r=tr[(tr.entry_ts>=lo)&(tr.entry_ts<hi)]
 if len(r)==0: return {'n':0}
 s=stats(r); return {'n':s['n'],'net':s['net_r'],'avg':s['avg_r'],'win':s['win_rate'],'pf':s['pf'],'dd':s['max_dd_r']}
rows=[]
for mode in ('none','bull21_55','bear21_55'):
 for di in ('long_di','bear_di'):
  for adx in (20,30,40):
   for rsi in (25,30,35):
    for clv in (0.3,0.5):
     for atr in (20,40):
      for sn in ('all','weekday','london_ny'):
       ss=sess(sn)
       if mode=='none': reg=pd.Series(True,index=df.index)
       elif mode=='bull21_55': reg=df.h_ema21>df.h_ema55
       else: reg=df.h_ema21<df.h_ema55
       diok=(df.h_plus_di>df.h_minus_di) if di=='long_di' else (df.h_minus_di>df.h_plus_di)
       base=ss&reg&diok&(df.h_adx>=adx)&(df.m_atr_percentile>=atr)&(df.m_rsi14<rsi)&(df.m_clv>clv)
       x=df[base]; e=x.e_open.to_numpy(); rd=None
       for stop in (2.5,3.5):
        for tgt in (1.5,2,3):
         ex=df[base]; e=ex.e_open.to_numpy(); rd=stop*ex.m_atr.to_numpy(); sig=pd.DataFrame({'ts':ex.ts.to_numpy(),'side':'long','sl':e-rd,'tp':e+tgt*rd})
         tr=simulate(df,sig,timeout=10**9); f=met(tr); a=met(tr,0,SPLIT); c=met(tr,SPLIT,FULL); v=met(tr,VAL,FULL)
         if f.get('n',0)>=15: rows.append({'mode':mode,'di':di,'adx':adx,'rsi':rsi,'clv':clv,'atr':atr,'session':sn,'stop':stop,'tgt':tgt,'n':f['n'],'net':f['net'],'avg':f['avg'],'win':f['win'],'pf':f['pf'],'dd':f['dd'],'early_net':a.get('net',0),'cur_net':c.get('net',0),'val_net':v.get('net',0)})
x=pd.DataFrame(rows); x.to_csv('research/step12_xaut_reset/scan_long_adx_results.csv',index=False); print('rows',len(x)); print(x.sort_values('net',ascending=False).head(35).to_string(index=False))

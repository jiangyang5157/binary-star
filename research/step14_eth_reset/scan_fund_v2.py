import sys; sys.path.insert(0,'research/step9_eth_fut'); sys.path.insert(0,'scripts')
from lab import simulate, stats
from experiment_gate import _bootstrap_p05
import pandas as pd, numpy as np
pd.set_option('display.width',330)
df=pd.read_pickle('research/step14_eth_reset/eth_fut_funding_v2.pkl').sort_values('ts').reset_index(drop=True)
def trend(mode):
 e8,e21,e55=df.h_ema8,df.h_ema21,df.h_ema55; c=df.h_close; s8,s21,s55=df.h_ema8_slope,df.h_ema21_slope,df.h_ema55_slope
 if mode=='ma2': return e21>e55,e21<e55
 if mode=='ma2_px55': return (e21>e55)&(c>e55),(e21<e55)&(c<e55)
 if mode=='ma3': return (e8>e21)&(e21>e55),(e8<e21)&(e21<e55)
 if mode=='ma3_px55': return (e8>e21)&(e21>e55)&(c>e55),(e8<e21)&(e21<e55)&(c<e55)
 if mode=='ma2_slope': return (e21>e55)&(s21>0)&(s55>0),(e21<e55)&(s21<0)&(s55<0)
 if mode=='ma3_slope': return (e8>e21)&(e21>e55)&(s8>0)&(s21>0)&(s55>0),(e8<e21)&(e21<e55)&(s8<0)&(s21<0)&(s55<0)
 raise ValueError(mode)
def sess(name):
 h=df.hour; w=df.dow<5
 return {'all':pd.Series(True,index=df.index),'weekday':w,'london_ny':w&(h>=7)&(h<21),'ny_overlap':w&(h>=12)&(h<17),'asia':w&(h>=0)&(h<7)}[name]
def mk(mask,side,stop,tgt):
 q=df[mask]; e=q.e_open.to_numpy(); rd=stop*q.m_atr.to_numpy(); return pd.DataFrame({'ts':q.ts.to_numpy(),'side':side,'sl':e-rd if side=='long' else e+rd,'tp':e+tgt*rd if side=='long' else e-tgt*rd})
def m(tr):
 if len(tr)==0: return {}
 s=stats(tr); return {k:(round(s.get(k),3) if isinstance(s.get(k),float) else s.get(k)) for k in ('n','net_r','pf','max_dd_r')}
rows=[]
for mode in ('none','ma2','ma2_px55','ma3','ma3_px55','ma2_slope','ma3_slope'):
 for sn in ('all','weekday','london_ny','ny_overlap','asia'):
  if mode=='none': bull=bear=pd.Series(True,index=df.index)
  else: bull,bear=trend(mode)
  ss=sess(sn)
  for fthr in (80,85,90):
   for atr in (20,40,60):
    for stop,tgt in ((2.5,2),(3.5,3),(5,4),(5,8)):
     bl=bull&ss&(df.o_pct90<=100-fthr)&(df.m_atr_percentile>=atr); bs=bear&ss&(df.o_pct90>fthr)&(df.m_atr_percentile>=atr)
     sig=pd.concat([mk(bl,'long',stop,tgt),mk(bs,'short',stop,tgt)],ignore_index=True)
     a=simulate(df,sig,timeout=10**9); b=simulate(df,sig,timeout=72*4); ma=m(a); mb=m(b)
     if ma.get('n',0)<20 or mb.get('n',0)<20: continue
     ba=_bootstrap_p05(a.pnl_r.to_numpy()); bb=_bootstrap_p05(b.pnl_r.to_numpy())
     rows.append({'mode':mode,'session':sn,'fthr':fthr,'atr':atr,'stop':stop,'tgt':tgt,'n_no':ma['n'],'net_no':ma['net_r'],'pf_no':ma['pf'],'dd_no':ma['max_dd_r'],'boot_no':ba['mean_p05'],'n_std':mb['n'],'net_std':mb['net_r'],'pf_std':mb['pf'],'dd_std':mb['max_dd_r'],'boot_std':bb['mean_p05']})
x=pd.DataFrame(rows); x.to_csv('research/step14_eth_reset/fund_v2_results.csv',index=False); x['min_boot']=x[['boot_no','boot_std']].min(axis=1); x['min_net']=x[['net_no','net_std']].min(axis=1); print('rows',len(x)); print(x.sort_values(['min_boot','min_net'],ascending=False).head(30).to_string(index=False))

import sys; sys.path.insert(0,'research/step5'); sys.path.insert(0,'scripts')
from lab import load, simulate, stats
from experiment_gate import _bootstrap_p05
import pandas as pd, numpy as np
pd.set_option('display.width',320)
df=load()
def mk(mask,side,stop,tgt):
 x=df[mask]; e=x.e_open.to_numpy(); rd=stop*x.m_atr.to_numpy(); return pd.DataFrame({'ts':x.ts.to_numpy(),'side':side,'sl':e-rd if side=='long' else e+rd,'tp':e+tgt*rd if side=='long' else e-tgt*rd})
def m(tr):
 if len(tr)==0: return {'n':0}
 s=stats(tr); return {'n':s['n'],'net':s['net_r'],'pf':s['pf'],'dd':s['max_dd_r'],'win':s['win_rate']}
rows=[]
for mode in ('ma2_px55','ma2','ma3_px55'):
 e8,e21,e55=df.h_ema8,df.h_ema21,df.h_ema55; c=df.h_close
 if mode=='ma2_px55': bull=(e21>e55)&(c>e55); bear=(e21<e55)&(c<e55)
 elif mode=='ma2': bull=e21>e55; bear=e21<e55
 else: bull=(e8>e21)&(e21>e55)&(c>e55); bear=(e8<e21)&(e21<e55)&(c<e55)
 for sn in ('ny_overlap','london_ny'):
  w=df.dow<5; h=df.hour; ss=w&(h>=12)&(h<17) if sn=='ny_overlap' else w&(h>=7)&(h<21)
  for atr in (20,30,40,50,60):
   for stop in (2.5,3.0,3.5,4.0):
    for tgt in (1.5,2.0,2.5,3.0,4.0):
     base=ss&(df.m_atr_percentile>=atr)
     bl=bull&base&(df.m_low<=df.pd_val)&(df.m_close>df.pd_val); bs=bear&base&(df.m_high>=df.pd_vah)&(df.m_close<df.pd_vah)
     if bl.sum()==0 and bs.sum()==0: continue
     sig=pd.concat([mk(bl,'long',stop,tgt),mk(bs,'short',stop,tgt)],ignore_index=True)
     a=simulate(df,sig,timeout=10**9); b=simulate(df,sig,timeout=72*4); ma=m(a); mb=m(b)
     if ma.get('n',0)<20 or mb.get('n',0)<20: continue
     boota=_bootstrap_p05(a.pnl_r.to_numpy()); bootb=_bootstrap_p05(b.pnl_r.to_numpy())
     rows.append({'mode':mode,'session':sn,'atr':atr,'stop':stop,'tgt':tgt,'n_no':ma['n'],'net_no':ma['net'],'pf_no':ma['pf'],'dd_no':ma['dd'],'boot_no':boota['mean_p05'],'n_std':mb['n'],'net_std':mb['net'],'pf_std':mb['pf'],'dd_std':mb['dd'],'boot_std':bootb['mean_p05']})
x=pd.DataFrame(rows); x.to_csv('research/step13_btc_reset/pdva_grid_results.csv',index=False)
x['min_boot']=x[['boot_no','boot_std']].min(axis=1); x['min_net']=x[['net_no','net_std']].min(axis=1)
print('rows',len(x)); print('top min_boot/min_net'); print(x.sort_values(['min_boot','min_net'],ascending=False).head(25).to_string(index=False))

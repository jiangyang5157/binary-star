import sys; sys.path.insert(0,'research/step9_eth_fut'); sys.path.insert(0,'scripts')
from lab import simulate, stats
from experiment_gate import _bootstrap_p05
import pandas as pd
df=pd.read_pickle('research/step14_eth_reset/eth_fut_funding_v2.pkl').sort_values('ts').reset_index(drop=True)
def mk(mask,side,stop,tgt):
 q=df[mask]; e=q.e_open.to_numpy(); rd=stop*q.m_atr.to_numpy(); return pd.DataFrame({'ts':q.ts.to_numpy(),'side':side,'sl':e-rd if side=='long' else e+rd,'tp':e+tgt*rd if side=='long' else e-tgt*rd})
def m(tr):
 s=stats(tr); return {k:(round(s.get(k),3) if isinstance(s.get(k),float) else s.get(k)) for k in ('n','net_r','pf','max_dd_r')}
ss=(df.dow<5)&(df.hour>=12)&(df.hour<17); rows=[]
for mode in ('ma2','ma2_px55'):
 for fthr in (75,77,80,82,85):
  for atr in (10,15,20,25,30):
   for stop in (4.0,5.0,6.0):
    for tgt in (3.0,4.0,5.0,6.0):
     if mode=='ma2': bull=df.h_ema21>df.h_ema55; bear=df.h_ema21<df.h_ema55
     else: bull=(df.h_ema21>df.h_ema55)&(df.h_close>df.h_ema55); bear=(df.h_ema21<df.h_ema55)&(df.h_close<df.h_ema55)
     bl=bull&ss&(df.o_pct90<=100-fthr)&(df.m_atr_percentile>=atr); bs=bear&ss&(df.o_pct90>fthr)&(df.m_atr_percentile>=atr)
     sig=pd.concat([mk(bl,'long',stop,tgt),mk(bs,'short',stop,tgt)],ignore_index=True); a=simulate(df,sig,timeout=10**9); b=simulate(df,sig,timeout=72*4); ma=m(a); mb=m(b)
     if ma['n']<25 or mb['n']<25: continue
     ba=_bootstrap_p05(a.pnl_r.to_numpy()); bb=_bootstrap_p05(b.pnl_r.to_numpy())
     rows.append({'mode':mode,'fthr':fthr,'atr':atr,'stop':stop,'tgt':tgt,'n_no':ma['n'],'net_no':ma['net_r'],'pf_no':ma['pf'],'dd_no':ma['max_dd_r'],'boot_no':ba['mean_p05'],'n_std':mb['n'],'net_std':mb['net_r'],'pf_std':mb['pf'],'dd_std':mb['max_dd_r'],'boot_std':bb['mean_p05']})
x=pd.DataFrame(rows); x['min_boot']=x[['boot_no','boot_std']].min(axis=1); x['min_net']=x[['net_no','net_std']].min(axis=1); x.to_csv('research/step14_eth_reset/fund_refine_results.csv',index=False); print('rows',len(x)); print(x.sort_values(['min_boot','min_net'],ascending=False).head(25).to_string(index=False))

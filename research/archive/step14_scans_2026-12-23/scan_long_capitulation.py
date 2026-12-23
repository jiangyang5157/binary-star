import sys; sys.path.insert(0,'research/step9_eth_fut'); sys.path.insert(0,'scripts')
from lab import simulate, stats
from experiment_gate import _bootstrap_p05
import pandas as pd
df=pd.read_pickle('research/step14_eth_reset/eth_fut_funding_v2.pkl').sort_values('ts').reset_index(drop=True)
def sess(name):
 h=df.hour; w=df.dow<5
 return {'all':pd.Series(True,index=df.index),'weekday':w,'london_ny':w&(h>=7)&(h<21),'ny_overlap':w&(h>=12)&(h<17),'asia':w&(h>=0)&(h<7)}[name]
def mk(mask,stop,tgt):
 q=df[mask]; e=q.e_open.to_numpy(); rd=stop*q.m_atr.to_numpy(); return pd.DataFrame({'ts':q.ts.to_numpy(),'side':'long','sl':e-rd,'tp':e+tgt*rd})
def m(tr):
 if len(tr)==0: return {}
 s=stats(tr); return {k:(round(s.get(k),3) if isinstance(s.get(k),float) else s.get(k)) for k in ('n','net_r','pf','max_dd_r')}
rows=[]
for mode in ('none','bear21_55','bull21_55','ma3_bear','ma3_bull'):
 for sn in ('all','weekday','london_ny','ny_overlap','asia'):
  ss=sess(sn)
  for atr in (20,40,60):
   for rsi in (25,30,35,40):
    for clv in (0.2,0.3,0.5):
     if mode=='none': reg=pd.Series(True,index=df.index)
     elif mode=='bear21_55': reg=df.h_ema21<df.h_ema55
     elif mode=='bull21_55': reg=df.h_ema21>df.h_ema55
     elif mode=='ma3_bear': reg=(df.h_ema8<df.h_ema21)&(df.h_ema21<df.h_ema55)
     else: reg=(df.h_ema8>df.h_ema21)&(df.h_ema21>df.h_ema55)
     base=ss&reg&(df.m_atr_percentile>=atr)&(df.m_rsi14<rsi)&(df.m_clv>clv)
     for stop,tgt in ((2.5,2),(3.5,3),(5,4)):
      sig=mk(base,stop,tgt); a=simulate(df,sig,timeout=10**9); b=simulate(df,sig,timeout=72*4); ma=m(a); mb=m(b)
      if ma.get('n',0)<20 or mb.get('n',0)<20: continue
      ba=_bootstrap_p05(a.pnl_r.to_numpy()); bb=_bootstrap_p05(b.pnl_r.to_numpy())
      rows.append({'mode':mode,'session':sn,'atr':atr,'rsi':rsi,'clv':clv,'stop':stop,'tgt':tgt,'n_no':ma['n'],'net_no':ma['net_r'],'pf_no':ma['pf'],'dd_no':ma['max_dd_r'],'boot_no':ba['mean_p05'],'n_std':mb['n'],'net_std':mb['net_r'],'pf_std':mb['pf'],'dd_std':mb['max_dd_r'],'boot_std':bb['mean_p05']})
x=pd.DataFrame(rows); x['min_boot']=x[['boot_no','boot_std']].min(axis=1); x['min_net']=x[['net_no','net_std']].min(axis=1); x.to_csv('research/step14_eth_reset/long_capitulation_results.csv',index=False); print('rows',len(x)); print(x.sort_values(['min_boot','min_net'],ascending=False).head(30).to_string(index=False))

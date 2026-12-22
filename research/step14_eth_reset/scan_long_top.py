import sys; sys.path.insert(0,'research/step9_eth_fut'); sys.path.insert(0,'scripts')
from lab import simulate, stats
from experiment_gate import _bootstrap_p05
import pandas as pd
df=pd.read_pickle('research/step14_eth_reset/eth_fut_funding_v2.pkl').sort_values('ts').reset_index(drop=True); x=pd.read_csv('research/step14_eth_reset/scan_results.csv')
def trend(mode):
 e8,e21,e55=df.h_ema8,df.h_ema21,df.h_ema55; c=df.h_close; s8,s21,s55=df.h_ema8_slope,df.h_ema21_slope,df.h_ema55_slope
 if mode=='none': return pd.Series(True,index=df.index),pd.Series(True,index=df.index)
 if mode=='ma2': return e21>e55,e21<e55
 if mode=='ma2_px55': return (e21>e55)&(c>e55),(e21<e55)&(c<e55)
 if mode=='ma3': return (e8>e21)&(e21>e55),(e8<e21)&(e21<e55)
 if mode=='ma3_px55': return (e8>e21)&(e21>e55)&(c>e55),(e8<e21)&(e21<e55)&(c<e55)
 if mode=='ma3_slope': return (e8>e21)&(e21>e55)&(s8>0)&(s21>0)&(s55>0),(e8<e21)&(e21<e55)&(s8<0)&(s21<0)&(s55<0)
 if mode=='ma2_slope': return (e21>e55)&(s21>0)&(s55>0),(e21<e55)&(s21<0)&(s55<0)
def sess(name):
 h=df.hour; w=df.dow<5
 return {'all':pd.Series(True,index=df.index),'weekday':w,'london_ny':w&(h>=7)&(h<21),'ny_overlap':w&(h>=12)&(h<17),'asia':w&(h>=0)&(h<7)}[name]
def mk(mask,stop,tgt,limit=None):
 q=df[mask]; e=q.e_open.to_numpy() if limit is None else q.m_ema21.to_numpy(); rd=stop*q.m_atr.to_numpy(); d={'ts':q.ts.to_numpy(),'side':'long','sl':e-rd,'tp':e+tgt*rd}
 if limit is not None: d.update({'limit':e,'pending_timeout_min':120})
 return pd.DataFrame(d)
def build(r):
 fam=r.family; mode=r['mode']; ss=sess(r.session); atr=r.atr_min
 if fam=='BRK':
  b,s=trend(mode); n=int(r.lookback); hi=df.m_high.rolling(n).max().shift(1); b=b&ss&(df.m_close>hi)&(df.m_atr_percentile>=atr)
  if pd.notna(r.vol_ratio) and r.vol_ratio: b&=df.m_vol_ratio>=r.vol_ratio
  return mk(b,r.stop,r.tgt)
 if fam=='PB':
  b,s=trend(mode); bl=b&ss&(df.m_atr_percentile>=atr)&(df.m_rsi14<r.rsi)&(df.m_close>df.m_ema21)
  if r.vp=='poc': bl&=df.m_close>=df.m_poc
  return mk(bl,r.stop,r.tgt,limit='e21')
 if fam=='PDVA':
  b,s=trend(mode); bl=b&ss&(df.m_atr_percentile>=atr)&(df.m_low<=df.pd_val)&(df.m_close>df.pd_val); return mk(bl,r.stop,r.tgt)
 if fam=='FUND':
  b,s=trend(mode); bl=b&ss&(df.f_pct90<=(100-r.fthr))&(df.m_atr_percentile>=atr); return mk(bl,r.stop,r.tgt)
def m(tr):
 if len(tr)==0: return {}
 s=stats(tr); return {k:(round(s.get(k),3) if isinstance(s.get(k),float) else s.get(k)) for k in ('n','net_r','pf','max_dd_r')}
out=[]
for fam in ('BRK','PB','PDVA','FUND'):
 rows=x[x.family==fam].sort_values('long_net',ascending=False).head(40)
 for _,r in rows.iterrows():
  sig=build(r); a=simulate(df,sig,timeout=10**9); b=simulate(df,sig,timeout=72*4); ma=m(a); mb=m(b)
  if ma.get('n',0)<20 or mb.get('n',0)<20: continue
  ba=_bootstrap_p05(a.pnl_r.to_numpy()); bb=_bootstrap_p05(b.pnl_r.to_numpy())
  out.append({'family':fam,'mode':r['mode'],'session':r.session,'lookback':r.get('lookback'),'atr':r.atr_min,'vr':r.get('vol_ratio'),'rsi':r.get('rsi'),'vp':r.get('vp'),'fthr':r.get('fthr'),'stop':r.stop,'tgt':r.tgt,'n_no':ma['n'],'net_no':ma['net_r'],'pf_no':ma['pf'],'dd_no':ma['max_dd_r'],'boot_no':ba['mean_p05'],'n_std':mb['n'],'net_std':mb['net_r'],'pf_std':mb['pf'],'dd_std':mb['max_dd_r'],'boot_std':bb['mean_p05']})
o=pd.DataFrame(out); o['min_boot']=o[['boot_no','boot_std']].min(axis=1); o['min_net']=o[['net_no','net_std']].min(axis=1); o.to_csv('research/step14_eth_reset/long_top_results.csv',index=False); print('rows',len(o)); print(o.sort_values(['min_boot','min_net'],ascending=False).head(30).to_string(index=False))

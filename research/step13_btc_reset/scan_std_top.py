import sys; sys.path.insert(0,'research/step5')
from lab import load, simulate, stats
import pandas as pd, numpy as np
df=load(); x=pd.read_csv('research/step13_btc_reset/scan_results.csv')
def trend(mode):
 e8,e21,e55=df.h_ema8,df.h_ema21,df.h_ema55; c=df.h_close; s8,s21,s55=df.h_ema8_slope,df.h_ema21_slope,df.h_ema55_slope
 if mode=='ma2': return e21>e55,e21<e55
 if mode=='ma2_px55': return (e21>e55)&(c>e55),(e21<e55)&(c<e55)
 if mode=='ma3': return (e8>e21)&(e21>e55),(e8<e21)&(e21<e55)
 if mode=='ma3_px55': return (e8>e21)&(e21>e55)&(c>e55),(e8<e21)&(e21<e55)&(c<e55)
 if mode=='ma2_slope': return (e21>e55)&(s21>0)&(s55>0),(e21<e55)&(s21<0)&(s55<0)
 if mode=='ma3_slope': return (e8>e21)&(e21>e55)&(s8>0)&(s21>0)&(s55>0),(e8<e21)&(e21<e55)&(s8<0)&(s21<0)&(s55<0)
def sess(name):
 h=df.hour; w=df.dow<5
 return {'all':pd.Series(True,index=df.index),'weekday':w,'london_ny':w&(h>=7)&(h<21),'ny_overlap':w&(h>=12)&(h<17),'asia':w&(h>=0)&(h<7)}[name]
def mk(mask,side,stop,tgt,limit=None):
 q=df[mask]; e=q.e_open.to_numpy() if limit is None else q.m_ema21.to_numpy(); rd=stop*q.m_atr.to_numpy(); d={'ts':q.ts.to_numpy(),'side':side,'sl':e-rd if side=='long' else e+rd,'tp':e+tgt*rd if side=='long' else e-tgt*rd};
 if limit is not None: d.update({'limit':e,'pending_timeout_min':120})
 return pd.DataFrame(d)
def build(row):
 fam=row.family; mode=row['mode']; ss=sess(row.session)
 if fam=='BRK':
  b,r=trend(mode); n=int(row.lookback); hi=df.m_high.rolling(n).max().shift(1); lo=df.m_low.rolling(n).min().shift(1); b=b&ss&(df.m_close>hi)&(df.m_atr_percentile>=row.atr_min); r=r&ss&(df.m_close<lo)&(df.m_atr_percentile>=row.atr_min)
  if row.vol_ratio: b&=df.m_vol_ratio>=row.vol_ratio; r&=df.m_vol_ratio>=row.vol_ratio
  return pd.concat([mk(b,'long',row.stop,row.tgt),mk(r,'short',row.stop,row.tgt)],ignore_index=True)
 if fam=='PDVA':
  if mode=='none': b=r=pd.Series(True,index=df.index)
  else: b,r=trend(mode)
  bl=b&ss&(df.m_atr_percentile>=row.atr_min)&(df.m_low<=df.pd_val)&(df.m_close>df.pd_val); bs=r&ss&(df.m_atr_percentile>=row.atr_min)&(df.m_high>=df.pd_vah)&(df.m_close<df.pd_vah)
  return pd.concat([mk(bl,'long',row.stop,row.tgt),mk(bs,'short',row.stop,row.tgt)],ignore_index=True)
def m(tr):
 if len(tr)==0: return {}
 s=stats(tr); return {k:(round(s.get(k),3) if isinstance(s.get(k),float) else s.get(k)) for k in ('n','net_r','avg_r','win_rate','pf','max_dd_r')}
for fam in ('BRK','PDVA'):
 rows=x[x.family==fam].sort_values('net',ascending=False).head(60); out=[]
 for _,r in rows.iterrows():
  sig=build(r); a=m(simulate(df,sig,timeout=10**9)); b=m(simulate(df,sig,timeout=72*4));
  if a.get('n',0)>=30: out.append({'mode':r['mode'],'session':r.session,'lookback':r.get('lookback'),'atr':r.atr_min,'vr':r.get('vol_ratio'),'stop':r.stop,'tgt':r.tgt,'n_no':a['n'],'net_no':a['net_r'],'pf_no':a['pf'],'dd_no':a['max_dd_r'],'n_std':b['n'],'net_std':b['net_r'],'pf_std':b['pf'],'dd_std':b['max_dd_r']})
 o=pd.DataFrame(out).sort_values('net_std',ascending=False); print('\n===',fam,'top std among top60 noTO ==='); print(o.head(15).to_string(index=False))

import sys; sys.path.insert(0,'research/step5'); sys.path.insert(0,'scripts')
from lab import load, simulate, stats
from experiment_gate import _bootstrap_p05
import pandas as pd
df=load(); m=df.dow<5; h=df.hour
sess={'all':pd.Series(True,index=df.index),'weekday':m,'london_ny':m&(h>=7)&(h<21),'ny_overlap':m&(h>=12)&(h<17),'asia':m&(h>=0)&(h<7)}
rows=[]
for sn in ('asia','london_ny','weekday','ny_overlap'):
 ss=sess[sn]
 for n in (8,16,24):
  lo=df.m_low.rolling(n).min().shift(1)
  for atr in (20,40):
   for vr in (0,1.2):
    b=ss&(df.m_close<lo)&(df.m_atr_percentile>=atr)
    if vr: b&=df.m_vol_ratio>=vr
    for stop,tgt in ((3,5),(4,6),(5,8),(2,3)):
     q=df[b]; e=q.e_open.to_numpy(); rd=stop*q.m_atr.to_numpy()
     tr=simulate(df,pd.DataFrame({'ts':q.ts.to_numpy(),'side':'short','sl':e+rd,'tp':e-tgt*rd}),timeout=10**9)
     if len(tr)>=130:
      s=stats(tr); boot=_bootstrap_p05(tr.pnl_r.to_numpy())['mean_p05']
      rows.append({'session':sn,'n_look':n,'atr':atr,'vr':vr,'stop':stop,'tgt':tgt,'n':len(tr),'net':round(s['net_r'],2),'avg':round(s['avg_r'],3),'pf':round(s['pf'],2),'dd':round(s['max_dd_r'],1),'boot':round(boot,3)})
pd.DataFrame(rows).to_csv('research/step17_btc_hf/scan_stops.csv',index=False)

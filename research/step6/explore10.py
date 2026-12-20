import sys; sys.path.insert(0,'research/step6')
from lab import *
import pandas as pd, numpy as np
pd.set_option('display.width',280)
df=load(); SPLIT=pd.Timestamp('2026-09-01',tz='UTC').value//10**6; VAL=int(pd.Timestamp("2026-11-01",tz="UTC").value//10**6); FULL=10**18
def sig(mask,side,stop,tgt):
 x=df[mask]; e=x.e_open.to_numpy(); atr=x.m_atr.to_numpy(); rd=stop*atr; sl=e-rd if side=='long' else e+rd; tp=e+tgt*rd if side=='long' else e-tgt*rd
 return pd.DataFrame({'ts':x.ts.to_numpy(),'side':side,'sl':sl,'tp':tp})
def ev(tag,tr):
 if len(tr)<15: return None
 f=stats(tr); e=stats(tr,0,SPLIT); c=stats(tr,SPLIT,FULL); v=stats(tr,VAL,FULL)
 return {'name':tag,'n':f['n'],'net':f['net_r'],'avg':f['avg_r'],'win':f['win_rate'],'pf':f['pf'],'dd':f['max_dd_r'],'early_n':e.get('n',0),'early_net':e.get('net_r') if e.get('n') else None,'cur_n':c.get('n',0),'cur_net':c.get('net_r') if c.get('n') else None,'val_n':v.get('n',0),'val_net':v.get('net_r') if v.get('n') else None,'tp_n':f['tp_n'],'sl_n':f['sl_n'],'to_n':f['to_n']}
rows=[]
for rsi_col in ('h_rsi14','h_rsi7'):
 for thr in (15,20,25,30):
  for stop in (1.0,1.5,2.0,2.5,3.0):
   for tgt in (0.4,0.6,0.8,1.0,1.5,2.0,3.0):
    L=df[rsi_col]<thr
    tr=simulate(df,sig(L,'long',stop,tgt)); r=ev(f'MRM {rsi_col}<{thr} long s{stop} t{tgt}',tr)
    if r: rows.append(r)
# short overbought options (for comparison; momentum/trend?)
for rsi_col in ('h_rsi14','h_rsi7'):
 for thr in (70,75,80,85):
  for stop in (1.5,2.5,3.0):
   for tgt in (1.0,1.5,2.0,3.0):
    S=df[rsi_col]>thr
    tr=simulate(df,sig(S,'short',stop,tgt)); r=ev(f'MRM-SHORT {rsi_col}>{thr} s{stop} t{tgt}',tr)
    if r: rows.append(r)
x=pd.DataFrame(rows); x.to_csv('research/step6/data/explore10_results.csv',index=False)
print('evaluated',len(x))
print('\n=== macro oversold long ==='); print(x[x.name.str.startswith('MRM ') & (x.n>=15)].sort_values('net',ascending=False).head(25).to_string(index=False))
print('\n=== top win (n>=20) ==='); print(x[x.n>=20].sort_values('win',ascending=False).head(20).to_string(index=False))

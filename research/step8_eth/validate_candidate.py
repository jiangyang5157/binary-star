import sys; sys.path.insert(0,'research/step8_eth')
from lab import *
import pandas as pd, numpy as np, json
pd.set_option('display.width',300)
FULL=10**18; SPLIT=pd.Timestamp('2026-09-01',tz='UTC').value//10**6; VAL=int(pd.Timestamp('2026-11-01',tz='UTC').value//10**6)
df=load()
def make(rsi=65.0, atr=60.0, stop=5.0, tgt=4.0):
 base=(df.h_align=='bearish_stack')&(df.m_rsi14>rsi)&(df.m_atr_percentile>=atr)
 x=df[base]; e=x.e_open.to_numpy(); rd=stop*x.m_atr.to_numpy()
 sig=pd.DataFrame({'ts':x.ts.to_numpy(),'side':'short','sl':e+rd,'tp':e-tgt*rd})
 return simulate(df,sig,timeout=10**9)
def boot(r):
 p=r.pnl_r.to_numpy(); rng=np.random.default_rng(7); m=np.mean(rng.choice(p,size=(2000,len(p)),replace=True),axis=1)
 return float(np.quantile(m,.05))
def row(tag,r):
 if r is None or len(r)==0: return {'tag':tag,'n':0}
 s=stats(r); return {'tag':tag,'n':s['n'],'net':round(s['net_r'],3),'avg':round(s['avg_r'],3),'win':round(s['win_rate'],3),'pf':round(s['pf'],3),'dd':round(s['max_dd_r'],3),'boot05':round(boot(r),3)}
tr=make(); print('=== PRIMARY ==='); print(row('all',tr))
for tag,sub in [('early <2026-09',tr[tr.entry_ts<SPLIT]),('current >=2026-09',tr[tr.entry_ts>=SPLIT]),('validation >=2026-11',tr[tr.entry_ts>=VAL])]:
 print(row(tag,sub))
qs=[]
tr['q']=pd.to_datetime(tr.entry_ts,unit='ms',utc=True).dt.tz_convert(None).dt.to_period('Q').astype(str)
for q,g in tr.groupby('q'): qs.append(row(q,g))
print('quarters'); print(pd.DataFrame(qs).to_string(index=False))
# sensitivity (lab, no interest; relative)
sens=[]
for rsi in (60,62,64,65,66,68,70):
 for atr in (55,60,65):
  sens.append(row(f'rsi{rsi} atr{atr}',make(rsi=rsi,atr=atr)))
for stop in (4.5,5.0,5.5):
 for tgt in (3.5,4.0,4.5):
  sens.append(row(f's{stop} t{tgt}',make(stop=stop,tgt=tgt)))
s=pd.DataFrame(sens); s.to_csv('research/step8_eth/data/candidate_sensitivity.csv',index=False)
print('\n=== sensitivity top; all ==='); print(s.sort_values('net',ascending=False).to_string(index=False))
print('\nPASS-like boot>0 count',int((s.boot05>0).sum()),'of',len(s))

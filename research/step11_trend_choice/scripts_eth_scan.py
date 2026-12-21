import sys; sys.path.insert(0,'research/step9_eth_fut')
from lab import simulate, stats
import pandas as pd, numpy as np
pd.set_option('display.width',300)
df=pd.read_pickle('research/step9_eth_fut/data/eth_fut_funding_features.pkl').sort_values('ts').reset_index(drop=True)
FULL=10**18; SPLIT=pd.Timestamp('2026-09-01',tz='UTC').value//10**6; VAL=int(pd.Timestamp('2026-11-01',tz='UTC').value//10**6)
def reg(mode):
 e8,e21,e55,e200=df.h_ema8,df.h_ema21,df.h_ema55,df.h_ema200; c=df.h_close; s8=df.h_ema8_slope; s21=df.h_ema21_slope; s55=df.h_ema55_slope
 if mode=='old': return df.h_align=='bearish_stack'
 if mode=='ma3': return (e8<e21)&(e21<e55)
 if mode=='ma3_slope': return (e8<e21)&(e21<e55)&(s8<0)&(s21<0)&(s55<0)
 if mode=='ma2': return e21<e55
 if mode=='ma2_slope': return (e21<e55)&(s21<0)&(s55<0)
 if mode=='fast': return (e8<e21)&(e21<e55)&(df.h_close<e55)
 if mode=='ma2_200': return (e21<e55)&(df.h_close<e200)
 raise ValueError(mode)
def met(tr,lo=0,hi=FULL):
 r=tr[(tr.entry_ts>=lo)&(tr.entry_ts<hi)]
 if len(r)==0: return {'n':0}
 s=stats(r); return {'n':s['n'],'net':s['net_r'],'avg':s['avg_r'],'win':s['win_rate'],'pf':s['pf'],'dd':s['max_dd_r']}
rows=[]
for mode in ('old','ma3','ma3_slope','ma2','ma2_slope','fast','ma2_200'):
 base=reg(mode)&(df.f_pct90>85)&(df.m_atr_percentile>=60)&(8*2.5*df.m_atr/df.m_close*100<=20)
 x=df[base]; e=x.e_open.to_numpy(); rd=2.5*x.m_atr.to_numpy(); sig=pd.DataFrame({'ts':x.ts.to_numpy(),'side':'short','sl':e+rd,'tp':e-8*rd})
 tr=simulate(df,sig,timeout=10**9); f=met(tr); e1=met(tr,0,SPLIT); c=met(tr,SPLIT,FULL); v=met(tr,VAL,FULL)
 rows.append({'mode':mode,'signals':len(x),'n':f.get('n',0),'net':f.get('net',0),'avg':f.get('avg',0),'win':f.get('win',0),'pf':f.get('pf',0),'dd':f.get('dd',0),'early_net':e1.get('net',0),'cur_net':c.get('net',0),'val_net':v.get('net',0)})
x=pd.DataFrame(rows); x.to_csv('research/step11_trend_choice/eth_scan_results.csv',index=False); print(x.to_string(index=False))

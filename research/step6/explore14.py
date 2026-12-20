import sys; sys.path.insert(0,'research/step6')
from lab import *
import pandas as pd, numpy as np
pd.set_option('display.width',280)
df=load(); SPLIT=pd.Timestamp('2026-09-01',tz='UTC').value//10**6; VAL=int(pd.Timestamp("2026-11-01",tz="UTC").value//10**6); FULL=10**18
for n in (20,40,60): df[f'hh{n}']=df.m_high.rolling(n).max().shift(1); df[f'll{n}']=df.m_low.rolling(n).min().shift(1)
def sig(mask,side,stop,tgt):
 x=df[mask]; e=x.e_open.to_numpy(); rd=stop*x.m_atr.to_numpy(); return pd.DataFrame({'ts':x.ts.to_numpy(),'side':side,'sl':e-rd if side=='long' else e+rd,'tp':e+tgt*rd if side=='long' else e-tgt*rd})
def ev(tag,tr):
 if len(tr)<15: return None
 f=stats(tr); e=stats(tr,0,SPLIT); c=stats(tr,SPLIT,FULL); v=stats(tr,VAL,FULL)
 return {'name':tag,'n':f['n'],'net':f['net_r'],'avg':f['avg_r'],'win':f['win_rate'],'pf':f['pf'],'dd':f['max_dd_r'],'early_n':e.get('n',0),'early_net':e.get('net_r'),'cur_n':c.get('n',0),'cur_net':c.get('net_r'),'val_n':v.get('n',0),'val_net':v.get('net_r'),'tp':f['tp_n'],'sl':f['sl_n'],'to':f['to_n']}
rows=[]
# short-only new-high flow divergence variants
flows={
 'cvd_bear': df.m_cvd_state=='bear',
 'cvd_bear_clv<.5': (df.m_cvd_state=='bear')&(df.m_clv<0.5),
 'cvd_bear_clv<.4': (df.m_cvd_state=='bear')&(df.m_clv<0.4),
 'cvd_bear_wick>.3': (df.m_cvd_state=='bear')&(df.m_upper_wick>0.3),
 'cvd_bear_taker<.45': (df.m_cvd_state=='bear')&(df.m_taker_buy<0.45),
 'cvd8<0': df.m_cvd_ratio8<0,
 'cvd8<-.05': df.m_cvd_ratio8<-0.05,
 'cvd8<-.1': df.m_cvd_ratio8<-0.1,
 'cvd24<0': df.m_cvd_ratio24<0,
 'cvd24<-.05': df.m_cvd_ratio24<-0.05,
 'taker<.45': df.m_taker_buy<0.45,
 'taker<.4': df.m_taker_buy<0.4,
 'rsi7>70+cvd_bear': (df.m_rsi7>70)&(df.m_cvd_state=='bear'),
 'rsi14>65+cvd_bear': (df.m_rsi14>65)&(df.m_cvd_state=='bear'),
 'vol>1.2+cvd_bear': (df.m_vol_ratio>1.2)&(df.m_cvd_state=='bear'),
}
for n in (20,40,60):
 for fname,flow in flows.items():
  S=(df.m_high>=df[f'hh{n}'])&flow
  for stop in (3.0,4.0,5.0):
   for tgt in (1.5,2.0,2.5,3.0):
    r=ev(f'EXT-S n{n} {fname} s{stop} t{tgt}',simulate(df,sig(S,'short',stop,tgt)))
    if r: rows.append(r)
x=pd.DataFrame(rows); x.to_csv('research/step6/data/explore14_results.csv',index=False)
print('n',len(x),'positive',(x.net>0).sum())
print(x[(x.n>=20)].sort_values('net',ascending=False).head(30).to_string(index=False))

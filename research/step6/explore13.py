import sys; sys.path.insert(0,'research/step6')
from lab import *
import pandas as pd, numpy as np
pd.set_option('display.width',280)
df=load(); SPLIT=pd.Timestamp('2026-09-01',tz='UTC').value//10**6; VAL=int(pd.Timestamp("2026-11-01",tz="UTC").value//10**6); FULL=10**18
df['rng']=df.f_macro_trend_range.fillna(False).astype(bool); df['mix']=df.h_align=='mixed'; df['rm']=df.rng|df.mix
df['utc_dist']=(df.m_close-df.m_vwap_utc)/df.m_atr
for n in (20,40): df[f'hh{n}']=df.m_high.rolling(n).max().shift(1); df[f'll{n}']=df.m_low.rolling(n).min().shift(1)
def sig(mask,side,stop,tgt):
 x=df[mask]; e=x.e_open.to_numpy(); rd=stop*x.m_atr.to_numpy(); sl=e-rd if side=='long' else e+rd; tp=e+tgt*rd if side=='long' else e-tgt*rd
 return pd.DataFrame({'ts':x.ts.to_numpy(),'side':side,'sl':sl,'tp':tp})
def ev(tag,parts):
 parts=[p for p in parts if p is not None and len(p)]
 if not parts: return None
 tr=pd.concat(parts,ignore_index=True)
 if len(tr)<15: return None
 f=stats(tr); e=stats(tr,0,SPLIT); c=stats(tr,SPLIT,FULL); v=stats(tr,VAL,FULL)
 return {'name':tag,'n':f['n'],'net':f['net_r'],'avg':f['avg_r'],'win':f['win_rate'],'pf':f['pf'],'dd':f['max_dd_r'],'early_net':e.get('net_r'),'cur_net':c.get('net_r'),'val_n':v.get('n',0),'val_net':v.get('net_r'),'long_n':f.get('long',{}).get('n',0),'long_net':f.get('long',{}).get('net_r'),'short_n':f.get('short',{}).get('n',0),'short_net':f.get('short',{}).get('net_r')}
def add(tag,L,S,stop,tgt):
 r=ev(tag,[simulate(df,sig(L,'long',stop,tgt)),simulate(df,sig(S,'short',stop,tgt))]);
 if r: rows.append(r)
rows=[]
# UTC VWAP fade + confirmation
for base_name,base in [('all',pd.Series(True,index=df.index)),('rm',df.rm)]:
 for k in (1.0,1.5,2.0,2.5,3.0):
  for conf_name,confL,confS in [('none',pd.Series(True,index=df.index),pd.Series(True,index=df.index)),('cvd',df.m_cvd_state=='bull',df.m_cvd_state=='bear'),('taker',df.m_taker_buy>0.55,df.m_taker_buy<0.45),('wick',df.m_lower_wick>0.25,df.m_upper_wick>0.25)]:
   for stop in (2.0,3.0,4.0):
    for tgt in (0.5,0.8,1.0,1.5,2.0):
     L=base&(df.utc_dist<-k)&confL; S=base&(df.utc_dist>k)&confS
     add(f'UTC {base_name} k{k} {conf_name} s{stop} t{tgt}',L,S,stop,tgt)
# New extreme + flow divergence
for base_name,base in [('all',pd.Series(True,index=df.index)),('rm',df.rm)]:
 for n in (20,40):
  for flow_name,flowL,flowS in [('cvd',df.m_cvd_state=='bull',df.m_cvd_state=='bear'),('taker',df.m_taker_buy>0.55,df.m_taker_buy<0.45),('clv',df.m_clv>0.6,df.m_clv<0.4),('cvdclv',(df.m_cvd_state=='bull')&(df.m_clv>0.6),(df.m_cvd_state=='bear')&(df.m_clv<0.4))]:
   for stop in (2.0,3.0,4.0):
    for tgt in (0.5,0.8,1.0,1.5,2.0):
     L=base&(df.m_low<=df[f'll{n}'])&flowL; S=base&(df.m_high>=df[f'hh{n}'])&flowS
     add(f'EXT {base_name} n{n} {flow_name} s{stop} t{tgt}',L,S,stop,tgt)
# Volume climax reversal
for base_name,base in [('all',pd.Series(True,index=df.index)),('rm',df.rm)]:
 for vol in (2.0,3.0):
  for conf_name,confL,confS in [('clv',df.m_clv>0.5,df.m_clv<0.5),('wick',df.m_lower_wick>0.3,df.m_upper_wick>0.3),('cvd',df.m_cvd_state=='bull',df.m_cvd_state=='bear')]:
   for stop in (2.0,3.0,4.0):
    for tgt in (0.5,0.8,1.0,1.5,2.0):
     L=base&(df.m_vol_ratio>vol)&(df.m_ret1<0)&confL; S=base&(df.m_vol_ratio>vol)&(df.m_ret1>0)&confS
     add(f'VOL {base_name} vol{vol} {conf_name} s{stop} t{tgt}',L,S,stop,tgt)
x=pd.DataFrame(rows); x.to_csv('research/step6/data/explore13_results.csv',index=False)
print('evaluated',len(x),'positive',(x.net>0).sum())
print(x[x.n>=20].sort_values('net',ascending=False).head(25).to_string(index=False))

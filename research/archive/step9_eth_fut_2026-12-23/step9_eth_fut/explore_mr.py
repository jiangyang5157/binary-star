import sys; sys.path.insert(0,'research/step9_eth_fut')
from lab import *
import pandas as pd, numpy as np
pd.set_option('display.width',280)
df=load(); SPLIT=pd.Timestamp('2026-09-01',tz='UTC').value//10**6; VAL=int(pd.Timestamp('2026-11-01',tz='UTC').value//10**6); FULL=10**18
df['rng']=df.f_macro_trend_range.fillna(False).astype(bool); df['dn']=df.f_macro_trend_down.fillna(False).astype(bool); df['up']=df.f_macro_trend_up.fillna(False).astype(bool)
df['bb_mid']=df.m_close.rolling(20).mean(); df['bb_std']=df.m_close.rolling(20).std(); df['bb_up']=df.bb_mid+2*df.bb_std; df['bb_lo']=df.bb_mid-2*df.bb_std
def sig(mask,side,stop,tgt):
 x=df[mask]; e=x.e_open.to_numpy(); rd=stop*x.m_atr.to_numpy(); return pd.DataFrame({'ts':x.ts.to_numpy(),'side':side,'sl':e-rd if side=='long' else e+rd,'tp':e+tgt*rd if side=='long' else e-tgt*rd})
def ev(tag,parts):
 parts=[p for p in parts if p is not None and len(p)]
 if not parts: return None
 tr=pd.concat(parts,ignore_index=True)
 if len(tr)<15: return None
 f=stats(tr); e=stats(tr,0,SPLIT); c=stats(tr,SPLIT,FULL); v=stats(tr,VAL,FULL)
 return {'name':tag,'n':f['n'],'net':f['net_r'],'avg':f['avg_r'],'win':f['win_rate'],'pf':f['pf'],'dd':f['max_dd_r'],'early_n':e.get('n',0),'early_net':e.get('net_r'),'cur_n':c.get('n',0),'cur_net':c.get('net_r'),'val_n':v.get('n',0),'val_net':v.get('net_r'),'long_n':f.get('long',{}).get('n',0),'long_net':f.get('long',{}).get('net_r'),'short_n':f.get('short',{}).get('n',0),'short_net':f.get('short',{}).get('net_r')}
rows=[]
# Long mean reversion candidates
long_bases={
 'h_below_val': df.h_price_loc=='below_val',
 'm_below_val': df.m_price_loc=='below_val',
 'h_above_vah': df.h_price_loc=='above_vah',
 'dn_below_val': df.dn&(df.m_price_loc=='below_val'),
 'rng_below_val': df.rng&(df.m_price_loc=='below_val'),
 'h_rsi<30': df.h_rsi14<30,
 'h_rsi<35': df.h_rsi14<35,
 'm_rsi<25': df.m_rsi14<25,
 'm_rsi<30': df.m_rsi14<30,
 'bb_lo': df.m_close<df.bb_lo,
 'h_vwap<-2': df.h_vwap24_dist_atr<-2,
 'm_vwap<-2': df.m_vwap24_dist_atr<-2,
}
for bname,b in long_bases.items():
 for atr_min in (0,30,50,60):
  for stop in (2.0,3.0,4.0,5.0):
   for tgt in (0.5,1.0,1.5,2.0,3.0,4.0,6.0,20.0):
    L=b&(df.m_atr_percentile>=atr_min)
    r=ev(f'LMR {bname} atr>={atr_min} s{stop} t{tgt}',[simulate(df,sig(L,'long',stop,tgt))])
    if r: rows.append(r)
# Short mean reversion candidates (overbought / above VAH)
short_bases={
 'above_vah': df.h_price_loc=='above_vah',
 'm_above_vah': df.m_price_loc=='above_vah',
 'm_rsi>70': df.m_rsi14>70,
 'm_rsi>75': df.m_rsi14>75,
 'bb_up': df.m_close>df.bb_up,
 'h_rsi>70': df.h_rsi14>70,
}
for bname,b in short_bases.items():
 for atr_min in (0,30,50,60):
  for stop in (2.0,3.0,4.0,5.0):
   for tgt in (0.5,1.0,1.5,2.0,3.0,4.0,6.0,20.0):
    S=b&(df.m_atr_percentile>=atr_min)
    r=ev(f'SMR {bname} atr>={atr_min} s{stop} t{tgt}',[simulate(df,sig(S,'short',stop,tgt))])
    if r: rows.append(r)
x=pd.DataFrame(rows); x.to_csv('research/step9_eth_fut/data/explore_mr_results.csv',index=False)
print('evaluated',len(x),'positive',(x.net>0).sum())
print('\n=== LONG top net ==='); print(x[x.name.str.startswith('LMR')].sort_values('net',ascending=False).head(30).to_string(index=False))
print('\n=== SHORT top net ==='); print(x[x.name.str.startswith('SMR')].sort_values('net',ascending=False).head(20).to_string(index=False))

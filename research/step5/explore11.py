import sys; sys.path.insert(0,'research/step5')
from lab import *
import pandas as pd, numpy as np
pd.set_option('display.width',260)
df=load(); SPLIT=pd.Timestamp('2025-12-24',tz='UTC').value//10**6; VAL=1792108800000; FULL=10**18
df['rng']=df.f_macro_trend_range.fillna(False).astype(bool); df['mix']=df.h_align=='mixed'; df['rm']=df.rng|df.mix
df['bb_mid']=df.m_close.rolling(20).mean(); df['bb_std']=df.m_close.rolling(20).std(); df['bb_up']=df.bb_mid+2*df.bb_std; df['bb_lo']=df.bb_mid-2*df.bb_std
def sig(mask,side,stop,tgt):
 x=df[mask]; e=x.e_open.to_numpy(); rd=stop*x.m_atr.to_numpy(); sl=e-rd if side=='long' else e+rd; tp=e+tgt*rd if side=='long' else e-tgt*rd
 return pd.DataFrame({'ts':x.ts.to_numpy(),'side':side,'sl':sl,'tp':tp})
def ev(tag,parts):
 parts=[p for p in parts if p is not None and len(p)]
 if not parts: return None
 tr=pd.concat(parts,ignore_index=True)
 if len(tr)<15: return None
 f=stats(tr); e=stats(tr,0,SPLIT); c=stats(tr,SPLIT,FULL); v=stats(tr,VAL,FULL)
 return {'name':tag,'n':f['n'],'net':f['net_r'],'avg':f['avg_r'],'win':f['win_rate'],'pf':f['pf'],'dd':f['max_dd_r'],'early_net':e.get('net_r'),'cur_net':c.get('net_r'),'val_n':v.get('n',0),'val_net':v.get('net_r'),'long_net':f.get('long',{}).get('net_r'),'short_net':f.get('short',{}).get('net_r')}
rows=[]
for base_name,base in [('rng',df.rng),('mix',df.mix),('rm',df.rm)]:
 for mode in ('e21','rsi7','bb'):
  for stop in (1.0,1.5,2.0,2.5):
   for tgt in (0.4,0.6,0.8,1.0,1.5):
    if mode=='e21':
     L=base&(df.m_close<df.m_ema21)&(df.m_close>df.m_ema55)&(df.m_rsi14<50); S=base&(df.m_close>df.m_ema21)&(df.m_close<df.m_ema55)&(df.m_rsi14>50)
    elif mode=='rsi7':
     L=base&(df.m_rsi7<25); S=base&(df.m_rsi7>75)
    else:
     L=base&(df.m_close<df.bb_lo); S=base&(df.m_close>df.bb_up)
    r=ev(f'MRX {base_name} {mode} s{stop} t{tgt}',[simulate(df,sig(L,'long',stop,tgt)),simulate(df,sig(S,'short',stop,tgt))])
    if r: rows.append(r)
# low volatility mean reversion
for vol_name,vol in [('lowatr',df.m_atr_percentile<25),('lowatr50',df.m_atr_percentile<50),('compress',df.m_vol_state=='compressing')]:
 for base_name,base in [('all',pd.Series(True,index=df.index)),('rm',df.rm)]:
  for rsiL,rsiS in [(25,75),(30,70),(35,65)]:
   for stop in (1.0,1.5,2.0):
    for tgt in (0.4,0.6,0.8,1.0,1.5):
     L=base&vol&(df.m_rsi7<rsiL); S=base&vol&(df.m_rsi7>rsiS)
     r=ev(f'MRV {vol_name} {base_name} rsi{rsiL}/{rsiS} s{stop} t{tgt}',[simulate(df,sig(L,'long',stop,tgt)),simulate(df,sig(S,'short',stop,tgt))])
     if r: rows.append(r)
x=pd.DataFrame(rows); x.to_csv('research/step5/data/explore11_results.csv',index=False)
print('evaluated',len(x),'positive',(x.net>0).sum()); print(x[x.n>=20].sort_values('net',ascending=False).head(20).to_string(index=False))

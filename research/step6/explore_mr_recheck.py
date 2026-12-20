import sys; sys.path.insert(0,'research/step6')
from lab import *
import pandas as pd, numpy as np
pd.set_option('display.width',280)
df=load(); SPLIT=pd.Timestamp('2026-09-01',tz='UTC').value//10**6; VAL=int(pd.Timestamp('2026-11-01',tz='UTC').value//10**6); FULL=10**18
df['rng']=df.f_macro_trend_range.fillna(False).astype(bool); df['dn']=df.f_macro_trend_down.fillna(False).astype(bool); df['up']=df.f_macro_trend_up.fillna(False).astype(bool)
df['bb_mid']=df.m_close.rolling(20).mean(); df['bb_std']=df.m_close.rolling(20).std(); df['bb_up']=df.bb_mid+2*df.bb_std; df['bb_lo']=df.bb_mid-2*df.bb_std
# use raw lab without timeout per signal? simulate accepts timeout param; we pass 288/384/192 for 72/96/48
def sig(mask,side,stop,tgt,lim=False):
 x=df[mask]; e=x.e_open.to_numpy(); limarr=x.m_ema21.to_numpy() if lim else e; rd=stop*x.m_atr.to_numpy()
 d={'ts':x.ts.to_numpy(),'side':side,'sl':limarr-rd if side=='long' else limarr+rd,'tp':limarr+tgt*rd if side=='long' else limarr-tgt*rd}
 if lim: d.update({'limit':limarr,'pending_timeout_min':120})
 return pd.DataFrame(d)
def ev(tag,L,S,stop,tgt,timeout):
 parts=[]
 if L is not None and L.any(): parts.append(simulate(df,sig(L,'long',stop,tgt),timeout=timeout))
 if S is not None and S.any(): parts.append(simulate(df,sig(S,'short',stop,tgt),timeout=timeout))
 if not parts: return None
 tr=pd.concat(parts,ignore_index=True)
 if len(tr)<15: return None
 f=stats(tr); e=stats(tr,0,SPLIT); c=stats(tr,SPLIT,FULL); v=stats(tr,VAL,FULL)
 return {'name':tag,'n':f['n'],'net':f['net_r'],'avg':f['avg_r'],'win':f['win_rate'],'pf':f['pf'],'dd':f['max_dd_r'],'early_net':e.get('net_r'),'cur_net':c.get('net_r'),'val_n':v.get('n',0),'val_net':v.get('net_r'),'long_net':f.get('long',{}).get('net_r'),'short_net':f.get('short',{}).get('net_r')}
rows=[]
bases={
 'h_below_val':df.h_price_loc=='below_val',
 'm_below_val':df.m_price_loc=='below_val',
 'dn_m_below_val':df.dn&(df.m_price_loc=='below_val'),
 'rng_m_below_val':df.rng&(df.m_price_loc=='below_val'),
 'h_rsi<20':df.h_rsi14<20,
 'h_rsi<25':df.h_rsi14<25,
 'h_rsi<30':df.h_rsi14<30,
 'm_rsi<25':df.m_rsi14<25,
 'm_rsi<30':df.m_rsi14<30,
 'bb_lo':df.m_close<df.bb_lo,
 'h_vwap<-2':df.h_vwap24_dist_atr<-2,
 'm_vwap<-2':df.m_vwap24_dist_atr<-2,
}
for bn,b in bases.items():
 for atr_min in (0,40,50,60):
  for stop in (3,4,5,6):
   for tgt in (1.5,2,3,4,6,20):
    for T in (48,72,96):
     L=b&(df.m_atr_percentile>=atr_min)
     r=ev(f'L {bn} atr>={atr_min} s{stop} t{tgt} T{T}',L,None,stop,tgt,T*4)
     if r: rows.append(r)
x=pd.DataFrame(rows); x.to_csv('research/step6/data/explore_mr_recheck_results.csv',index=False)
print('evaluated',len(x),'positive',(x.net>0).sum()); print(x.sort_values('net',ascending=False).head(30).to_string(index=False))

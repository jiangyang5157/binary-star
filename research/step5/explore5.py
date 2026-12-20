import sys; sys.path.insert(0,'research/step5')
from lab import *
import pandas as pd, numpy as np
pd.set_option('display.width',260)
df=load()
df['rng']=df.f_macro_trend_range.fillna(False).astype(bool); df['mix']=df.h_align=='mixed'; df['up']=df.f_macro_trend_up.fillna(False).astype(bool); df['dn']=df.f_macro_trend_down.fillna(False).astype(bool)
df['bull']=df.h_align=='bullish_stack'; df['bear']=df.h_align=='bearish_stack'
df['bb_mid']=df.m_close.rolling(20).mean(); df['bb_std']=df.m_close.rolling(20).std(); df['bb_up']=df.bb_mid+2*df.bb_std; df['bb_lo']=df.bb_mid-2*df.bb_std
SPLIT=pd.Timestamp('2025-12-24',tz='UTC').value//10**6; FULL=10**18

def sig_mkt(mask,side,stop,tgt):
 x=df[mask]; e=x.e_open.to_numpy(); rdist=stop*x.m_atr.to_numpy(); sl=e-rdist if side=='long' else e+rdist; tp=e+tgt*rdist if side=='long' else e-tgt*rdist
 return pd.DataFrame({'ts':x.ts.to_numpy(),'side':side,'sl':sl,'tp':tp})
def sig_lim(mask,side,lim_arr,stop,tgt,pto=120):
 x=df[mask]; lim=lim_arr[mask].to_numpy(); rdist=stop*x.m_atr.to_numpy(); sl=lim-rdist if side=='long' else lim+rdist; tp=lim+tgt*rdist if side=='long' else lim-tgt*rdist
 return pd.DataFrame({'ts':x.ts.to_numpy(),'side':side,'sl':sl,'tp':tp,'limit':lim,'pending_timeout_min':pto})
def ev(tag, parts):
 parts=[p for p in parts if p is not None and len(p)]
 if not parts: return None
 tr=pd.concat(parts,ignore_index=True)
 if len(tr)<15: return None
 f=stats(tr); e=stats(tr,0,SPLIT); c=stats(tr,SPLIT,FULL)
 return {'name':tag,'n':f['n'],'net':f['net_r'],'avg':f['avg_r'],'win':f['win_rate'],'pf':f['pf'],'dd':f['max_dd_r'],'early_n':e['n'],'early_net':e['net_r'],'cur_n':c['n'],'cur_net':c['net_r'],'long_n':f.get('long',{}).get('n',0),'long_net':f.get('long',{}).get('net_r'),'short_n':f.get('short',{}).get('n',0),'short_net':f.get('short',{}).get('net_r')}
rows=[]
# VAH rejection short / VAL reclaim long, macro range/mixed
for base_name,base in [('rng',df.rng),('mix',df.mix),('rng_mix',df.rng|df.mix),('all',pd.Series(True,index=df.index))]:
 for stop in (1.0,1.5,2.0,2.5,3.0):
  for tgt in (0.5,0.8,1.0,1.5,2.0):
   S=base & (df.m_high>=df.h_vah) & (df.m_close<df.h_vah) & (df.m_close>df.h_val)
   L=base & (df.m_low<=df.h_val) & (df.m_close>df.h_val) & (df.m_close<df.h_vah)
   r=ev(f'VPREJ {base_name} s{stop} t{tgt}',[simulate(df,sig_mkt(S,'short',stop,tgt)),simulate(df,sig_mkt(L,'long',stop,tgt))])
   if r: rows.append(r)
# Bollinger band rejection (close back inside) market
for base_name,base in [('rng',df.rng),('mix',df.mix),('rng_mix',df.rng|df.mix),('all',pd.Series(True,index=df.index))]:
 for stop in (1.0,1.5,2.0,2.5,3.0):
  for tgt in (0.4,0.6,0.8,1.0,1.5):
   S=base & (df.m_high>=df.bb_up) & (df.m_close<df.bb_up)
   L=base & (df.m_low<=df.bb_lo) & (df.m_close>df.bb_lo)
   r=ev(f'BBREJ {base_name} s{stop} t{tgt}',[simulate(df,sig_mkt(S,'short',stop,tgt)),simulate(df,sig_mkt(L,'long',stop,tgt))])
   if r: rows.append(r)
# Bollinger limit at band (short limit upper; long limit lower), touches within pending
for base_name,base in [('rng',df.rng),('mix',df.mix),('rng_mix',df.rng|df.mix),('all',pd.Series(True,index=df.index))]:
 for stop in (1.0,1.5,2.0,2.5):
  for tgt in (0.4,0.6,0.8,1.0,1.5):
   S=base & (df.m_close<df.bb_up)
   L=base & (df.m_close>df.bb_lo)
   r=ev(f'BBLIM {base_name} s{stop} t{tgt}',[simulate(df,sig_lim(S,'short',df.bb_up,stop,tgt)),simulate(df,sig_lim(L,'long',df.bb_lo,stop,tgt))])
   if r: rows.append(r)
# RSI extremes + bollinger band
for base_name,base in [('rng',df.rng),('mix',df.mix),('rng_mix',df.rng|df.mix),('all',pd.Series(True,index=df.index))]:
 for rsiL,rsiS in [(30,70),(25,75),(35,65),(20,80)]:
  for stop in (1.5,2.5,3.0):
   for tgt in (0.6,1.0,1.5):
    S=base & (df.m_rsi7>rsiS) & (df.m_close<df.bb_up)
    L=base & (df.m_rsi7<rsiL) & (df.m_close>df.bb_lo)
    r=ev(f'RSIBB {base_name} rsi{rsiL}/{rsiS} s{stop} t{tgt}',[simulate(df,sig_mkt(S,'short',stop,tgt)),simulate(df,sig_mkt(L,'long',stop,tgt))])
    if r: rows.append(r)
x=pd.DataFrame(rows); x.to_csv('research/step5/data/explore5_results.csv',index=False)
print('evaluated',len(x))
for fam in ('VPREJ','BBREJ','BBLIM','RSIBB'):
 y=x[x.name.str.startswith(fam)].sort_values('net',ascending=False).head(10); print('\n===',fam,'==='); print(y[['name','n','net','avg','win','pf','dd','early_net','cur_net','long_net','short_net']].to_string(index=False))

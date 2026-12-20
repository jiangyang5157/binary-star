import sys; sys.path.insert(0,'research/step5')
from lab import *
import pandas as pd, numpy as np
pd.set_option('display.width',260)
df=load()
df['bull']=df.h_align=='bullish_stack'; df['bear']=df.h_align=='bearish_stack'; df['mix']=df.h_align=='mixed'; df['rng']=df.f_macro_trend_range.fillna(False).astype(bool)
df['in_va']=df.m_close.between(df.h_val,df.h_vah); df['above200']=df.m_close>df.m_ema200; df['below200']=df.m_close<df.m_ema200
df['above55']=df.m_close>df.m_ema55; df['below55']=df.m_close<df.m_ema55
SPLIT=pd.Timestamp('2025-12-24',tz='UTC').value//10**6; FULL=10**18

def sig(mask,side,limit_arr,stop,tgt,pto=120):
 x=df[mask].copy(); lim=limit_arr[mask].to_numpy(); atr=x.m_atr.to_numpy(); risk=stop*atr+SLIP
 if side=='long': sl=lim-risk; tp=lim+tgt*risk
 else: sl=lim+risk; tp=lim-tgt*risk
 return pd.DataFrame({'ts':x.ts.to_numpy(),'side':side,'sl':sl,'tp':tp,'limit':lim,'pending_timeout_min':pto})
def ev(tag, parts):
 tr=pd.concat(parts,ignore_index=True) if parts else pd.DataFrame()
 if len(tr)<15: return None
 f=stats(tr); e=stats(tr,0,SPLIT); c=stats(tr,SPLIT,FULL)
 return {'name':tag,'n':f['n'],'net':f['net_r'],'avg':f['avg_r'],'win':f['win_rate'],'pf':f['pf'],'dd':f['max_dd_r'],'early_n':e['n'],'early_net':e['net_r'],'cur_n':c['n'],'cur_net':c['net_r'],'long_n':f.get('long',{}).get('n',0),'long_net':f.get('long',{}).get('net_r'),'short_n':f.get('short',{}).get('n',0),'short_net':f.get('short',{}).get('net_r')}
rows=[]
# VP edge fade at macro VAH / VAL with limit, macro range or mixed
for base_name,base in [('rng',df.rng),('mix',df.mix),('rng_mix',df.rng|df.mix),('all',pd.Series(True,index=df.index))]:
 for side,limcol in [('short','h_vah'),('long','h_val')]:
  for near in (0.0,0.3,0.6,1.0):
   if side=='short':
    cond=base & (df.m_close<df.h_vah) & (df.m_high>=df.h_vah-near*df.m_atr) & (df.m_close>df.h_val)
   else:
    cond=base & (df.m_close>df.h_val) & (df.m_low<=df.h_val+near*df.m_atr) & (df.m_close<df.h_vah)
   for stop in (1.0,1.5,2.0,2.5):
    for tgt in (0.8,1.0,1.5,2.0):
     s=sig(cond,side,df[limcol],stop,tgt)
     r=ev(f'VPF {base_name} {side} {limcol} near{near} s{stop} t{tgt}',[simulate(df,s)] if len(s) else [])
     if r: rows.append(r)
# Trend pullback with limit at micro EMA21, from above (long) / below (short)
for base_name,baseL,baseS in [('bull',df.bull,df.bear),('align',df.xt_trend_align=='aligned_up',df.xt_trend_align=='aligned_down')]:
 for rsiL,rsiS in [(40,60),(45,55),(50,50),(55,45)]:
  for stop in (2.5,3.0,4.0):
   for tgt in (3,4,5,6):
    L=baseL&df.above200&df.above55&(df.m_rsi14<rsiL)&(df.m_close>df.m_ema21)
    S=baseS&df.below200&df.below55&(df.m_rsi14>rsiS)&(df.m_close<df.m_ema21)
    parts=[]
    if L.any(): parts.append(simulate(df,sig(L,'long',df.m_ema21,stop,tgt)))
    if S.any(): parts.append(simulate(df,sig(S,'short',df.m_ema21,stop,tgt)))
    r=ev(f'TPL {base_name} rsiL{rsiL}/S{rsiS} limEMA21 s{stop} t{tgt}',parts)
    if r: rows.append(r)
# Trend pullback limit at current close (B0 style but pullback order at close)
for base_name,baseL,baseS in [('bull',df.bull,df.bear)]:
 for stop in (2.5,3.0,4.0):
  for tgt in (3,4,5,6):
   L=baseL&df.above200&df.above55&(df.m_rsi14<45)&(df.m_close<=df.m_ema21)
   S=baseS&df.below200&df.below55&(df.m_rsi14>55)&(df.m_close>=df.m_ema21)
   parts=[]
   if L.any(): parts.append(simulate(df,sig(L,'long',df.m_close,stop,tgt)))
   if S.any(): parts.append(simulate(df,sig(S,'short',df.m_close,stop,tgt)))
   r=ev(f'TPL-close {base_name} s{stop} t{tgt}',parts)
   if r: rows.append(r)
x=pd.DataFrame(rows); x.to_csv('research/step5/data/explore4_results.csv',index=False)
print('evaluated',len(x))
for fam in ('VPF','TPL '):
 y=x[x.name.str.startswith(fam)].sort_values('net',ascending=False).head(20); print('\n===',fam,'==='); print(y[['name','n','net','avg','win','pf','dd','early_n','early_net','cur_n','cur_net','long_n','long_net','short_n','short_net']].to_string(index=False))

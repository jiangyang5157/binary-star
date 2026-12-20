import sys; sys.path.insert(0,'research/step6')
from lab import *
import pandas as pd, numpy as np
pd.set_option('display.width',260); pd.set_option('display.max_rows',100)
df=load()
for n in (20,40,60):
 df[f'hh{n}']=df['m_high'].rolling(n).max().shift(1); df[f'll{n}']=df['m_low'].rolling(n).min().shift(1)
df['bull']=df.h_align=='bullish_stack'; df['bear']=df.h_align=='bearish_stack'
df['above200']=df.m_close>df.m_ema200; df['below200']=df.m_close<df.m_ema200
df['above55']=df.m_close>df.m_ema55; df['below55']=df.m_close<df.m_ema55
df['below21']=df.m_close<=df.m_ema21; df['above21']=df.m_close>=df.m_ema21
df['below8']=df.m_close<=df.m_ema8; df['above8']=df.m_close>=df.m_ema8
SPLIT=pd.Timestamp('2026-09-01',tz='UTC').value//10**6; FULL=10**18

def sig(mask,side,stop,tgt):
 x=df[mask]; e=x.e_open.to_numpy(); risk=stop*x.m_atr.to_numpy()+SLIP
 return pd.DataFrame({'ts':x.ts.to_numpy(),'side':side,'sl':e-risk if side=='long' else e+risk,'tp':e+tgt*risk if side=='long' else e-tgt*risk})
def eval(tag,L,S,stop,tgt):
 parts=[]
 for side,mask in (('long',L),('short',S)):
  if mask is not None:
   s=sig(mask,side,stop,tgt)
   if len(s): parts.append(simulate(df,s))
 tr=pd.concat(parts,ignore_index=True) if parts else pd.DataFrame()
 if len(tr)<15: return None
 f=stats(tr); e=stats(tr,0,SPLIT); c=stats(tr,SPLIT,FULL)
 return {'name':tag,'n':f['n'],'net':f['net_r'],'avg':f['avg_r'],'win':f['win_rate'],'pf':f['pf'],'dd':f['max_dd_r'],'early_n':e['n'],'early_net':e['net_r'],'cur_n':c['n'],'cur_net':c['net_r'],'long_n':f.get('long',{}).get('n',0),'long_net':f.get('long',{}).get('net_r'),'short_n':f.get('short',{}).get('n',0),'short_net':f.get('short',{}).get('net_r'),'tr':tr}

rows=[]
# B0-like pullback, both sides, vary stop/target/rsi
for rsiL in (35,40,45,50):
 for rsiS in (50,55,60,65):
  for ema21mode in ('below21','below8'):
   L=df.bull & df.above200 & df.above55 & (df.m_rsi14<rsiL) & (df.below21 if ema21mode=='below21' else df.below8)
   S=df.bear & df.below200 & df.below55 & (df.m_rsi14>rsiS) & (df.above21 if ema21mode=='above21' else df.above8)
   for stop in (2.5,3.0,3.5,4.0):
    for tgt in (3,4,5,6):
     r=eval(f'P bull/ bear rsiL{rsiL} rsiS{rsiS} {ema21mode} s{stop} t{tgt}',L,S,stop,tgt)
     if r: rows.append(r)
# B0 exact / single-side variants
L0=df.bull & df.above200 & df.above55 & (df.m_rsi14<40) & df.below21
S0=df.bear & df.below200 & df.below55 & (df.m_rsi14>60) & df.above21
for stop in (2.5,3.0,3.5,4.0):
 for tgt in (3,4,5,6):
  r=eval(f'B0exact Lonly s{stop} t{tgt}',L0,None,stop,tgt); 
  if r: rows.append(r)
  r=eval(f'B0exact Sonly s{stop} t{tgt}',None,S0,stop,tgt)
  if r: rows.append(r)
# breakout h_align
for n in (20,40,60):
 for volmin in (1.0,1.2):
  L=df.bull & (df.m_close>df[f'hh{n}']) & (df.m_vol_ratio>volmin)
  S=df.bear & (df.m_close<df[f'll{n}']) & (df.m_vol_ratio>volmin)
  for stop in (2.5,3.0,3.5):
   for tgt in (3,4,5):
    r=eval(f'BR bull/bear br{n} vol>{volmin} s{stop} t{tgt}',L,S,stop,tgt)
    if r: rows.append(r)
print('evaluated',len(rows))
x=pd.DataFrame([{k:v for k,v in r.items() if k!='tr'} for r in rows])
x.to_csv('research/step6/data/explore2_results.csv',index=False)
print('\n=== TOP by full net (all) ==='); print(x.sort_values('net',ascending=False).head(25).to_string(index=False))
print('\n=== TOP long net ==='); print(x[x.long_n>=15].sort_values('long_net',ascending=False).head(15).to_string(index=False))
print('\n=== TOP short net ==='); print(x[x.short_n>=15].sort_values('short_net',ascending=False).head(15).to_string(index=False))

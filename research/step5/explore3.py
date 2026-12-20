import sys; sys.path.insert(0,'research/step5')
from lab import *
import pandas as pd, numpy as np
pd.set_option('display.width',260)
df=load()
df['bull']=df.h_align=='bullish_stack'; df['bear']=df.h_align=='bearish_stack'; df['mix']=df.h_align=='mixed'; df['rng']=df.f_macro_trend_range.fillna(False).astype(bool); df['up']=df.f_macro_trend_up.fillna(False).astype(bool); df['dn']=df.f_macro_trend_down.fillna(False).astype(bool)
SPLIT=pd.Timestamp('2025-12-24',tz='UTC').value//10**6; FULL=10**18

def sig(mask,side,stop,tgt):
 x=df[mask]; e=x.e_open.to_numpy(); risk=stop*x.m_atr.to_numpy()+SLIP
 return pd.DataFrame({'ts':x.ts.to_numpy(),'side':side,'sl':e-risk if side=='long' else e+risk,'tp':e+tgt*risk if side=='long' else e-tgt*risk})
def ev(tag,L,S,stop,tgt):
 parts=[]
 for side,mask in (('long',L),('short',S)):
  if mask is not None:
   s=sig(mask,side,stop,tgt)
   if len(s): parts.append(simulate(df,s))
 if not parts: return None
 tr=pd.concat(parts,ignore_index=True); f=stats(tr)
 if f['n']<15: return None
 e=stats(tr,0,SPLIT); c=stats(tr,SPLIT,FULL)
 return {'name':tag,'n':f['n'],'net':f['net_r'],'avg':f['avg_r'],'win':f['win_rate'],'pf':f['pf'],'dd':f['max_dd_r'],'early_n':e['n'],'early_net':e['net_r'],'cur_n':c['n'],'cur_net':c['net_r'],'long_n':f.get('long',{}).get('n',0),'long_net':f.get('long',{}).get('net_r'),'short_n':f.get('short',{}).get('n',0),'short_net':f.get('short',{}).get('net_r')}
rows=[]
# plain trend filter, no pullback
for filtname,Lbase,Sbase in [('h_align',df.bull,df.bear),('bullflow',df.f_macro_bull_flow.fillna(False).astype(bool),df.f_macro_bear_flow.fillna(False).astype(bool)),('align',df.xt_trend_align=='aligned_up',df.xt_trend_align=='aligned_down')]:
 for extra_name,L,S in [('raw',Lbase,Sbase),('above200',Lbase&(df.m_close>df.m_ema200),Sbase&(df.m_close<df.m_ema200)),('pullbackRSI',Lbase&(df.m_rsi14<45),Sbase&(df.m_rsi14>55)),('pullbackE21',Lbase&(df.m_close<=df.m_ema21),Sbase&(df.m_close>=df.m_ema21))]:
  for stop in (2.5,3.0,4.0,5.0):
   for tgt in (3,4,5,6,8,20):
    r=ev(f'TR {filtname} {extra_name} s{stop} t{tgt}',L,S,stop,tgt)
    if r: rows.append(r)
# mean reversion: overbought in range/mix short; oversold in range/down long
for base_name,baseS,baseL in [('rng',df.rng,df.rng),('mix',df.mix,df.mix),('rng_mix',df.rng|df.mix,df.rng|df.mix)]:
 for rsi_name,condS,condL in [('rsi7>75',df.m_rsi7>75,df.m_rsi7<25),('rsi14>70',df.m_rsi14>70,df.m_rsi14<30),('rsi7>80',df.m_rsi7>80,df.m_rsi7<20)]:
  S=baseS&condS; L=baseL&condL
  for stop in (1.5,2.0,2.5,3.0):
   for tgt in (0.4,0.6,0.8,1.0,1.5):
    r=ev(f'MR {base_name} {rsi_name} s{stop} t{tgt}',L,S,stop,tgt)
    if r: rows.append(r)
# long-only oversold in dn/bear; short-overbought in bull? (trend continuation, not MR)
for base_name,baseL,baseS in [('dn',df.dn,df.bull),('bear',df.bear,df.bull)]:
 for rsi_name,condL,condS in [('rsi14<30',df.m_rsi14<30,df.m_rsi14>70),('rsi7<25',df.m_rsi7<25,df.m_rsi7>75)]:
  L=baseL&condL; S=baseS&condS
  for stop in (1.5,2.0,2.5,3.0):
   for tgt in (0.6,1.0,1.5,2.0,3.0):
    r=ev(f'MR-C {base_name}/{base_name} {rsi_name} s{stop} t{tgt}',L,S,stop,tgt)
    if r: rows.append(r)
x=pd.DataFrame(rows); x.to_csv('research/step5/data/explore3_results.csv',index=False)
print('evaluated',len(x))
print('\n=== TOP net ==='); print(x.sort_values('net',ascending=False).head(25).to_string(index=False))
print('\n=== TOP long net ==='); print(x[x.long_n>=15].sort_values('long_net',ascending=False).head(20).to_string(index=False))

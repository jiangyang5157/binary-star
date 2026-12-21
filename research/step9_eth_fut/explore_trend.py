import sys; sys.path.insert(0,'research/step9_eth_fut')
from lab import *
import pandas as pd, numpy as np
pd.set_option('display.width',280)
df=load(); SPLIT=pd.Timestamp('2026-09-01',tz='UTC').value//10**6; VAL=int(pd.Timestamp('2026-11-01',tz='UTC').value//10**6); FULL=10**18
df['bull']=df.h_align=='bullish_stack'; df['bear']=df.h_align=='bearish_stack'; df['up']=df.f_macro_trend_up.fillna(False).astype(bool); df['dn']=df.f_macro_trend_down.fillna(False).astype(bool)
df['above200']=df.m_close>df.m_ema200; df['below200']=df.m_close<df.m_ema200; df['above55']=df.m_close>df.m_ema55; df['below55']=df.m_close<df.m_ema55
def sig(mask,side,stop,tgt,lim_mode='market'):
 x=df[mask]; e=x.e_open.to_numpy(); lim=x.m_ema21.to_numpy() if lim_mode=='limit' else e; rd=stop*x.m_atr.to_numpy()
 d={'ts':x.ts.to_numpy(),'side':side,'sl':lim-rd if side=='long' else lim+rd,'tp':lim+tgt*rd if side=='long' else lim-tgt*rd}
 if lim_mode=='limit': d.update({'limit':lim,'pending_timeout_min':120})
 return pd.DataFrame(d)
def ev(tag,parts):
 parts=[p for p in parts if p is not None and len(p)]
 if not parts: return None
 tr=pd.concat(parts,ignore_index=True)
 if len(tr)<15: return None
 f=stats(tr); e=stats(tr,0,SPLIT); c=stats(tr,SPLIT,FULL); v=stats(tr,VAL,FULL)
 return {'name':tag,'n':f['n'],'net':f['net_r'],'avg':f['avg_r'],'win':f['win_rate'],'pf':f['pf'],'dd':f['max_dd_r'],'early_n':e.get('n',0),'early_net':e.get('net_r'),'cur_n':c.get('n',0),'cur_net':c.get('net_r'),'val_n':v.get('n',0),'val_net':v.get('net_r'),'long_n':f.get('long',{}).get('n',0),'long_net':f.get('long',{}).get('net_r'),'short_n':f.get('short',{}).get('n',0),'short_net':f.get('short',{}).get('net_r')}
rows=[]
# Trend: bearish/bear macro + micro below EMAs + RSI pullback; short; ATR filter; market or limit
for trend_name,trend in [('bear_stack',df.bear),('dnflag',df.dn)]:
 for micro_name,micro in [('below200_55',df.below200&df.below55),('below55',df.below55),('none',pd.Series(True,index=df.index))]:
  for rsi_mode in ('none','rsi>50','rsi>60'):
   base=trend&micro
   if rsi_mode=='rsi>50': base=base&(df.m_rsi14>50)
   if rsi_mode=='rsi>60': base=base&(df.m_rsi14>60)
   for atr_min in (0,20,40,50,60):
    for stop in (2.5,3.5,4.0,5.0):
     for tgt in (3,4,5,6,8,20):
      for lim_mode in ('market','limit'):
       S=base&(df.m_atr_percentile>=atr_min)
       if lim_mode=='limit': S=S&(df.m_close<df.m_ema21)  # pullback under EMA21 then sell limit at EMA21
       r=ev(f'SHORT {trend_name} {micro_name} {rsi_mode} atr>={atr_min} s{stop} t{tgt} {lim_mode}',[simulate(df,sig(S,'short',stop,tgt,lim_mode))])
       if r: rows.append(r)
# long trend small for completeness
for trend_name,trend in [('bull_stack',df.bull),('upflag',df.up)]:
 for micro_name,micro in [('above200_55',df.above200&df.above55),('above55',df.above55),('none',pd.Series(True,index=df.index))]:
  for atr_min in (20,40,60):
   for stop in (3.0,4.0,5.0):
    for tgt in (4,6,8,20):
     for lim_mode in ('market','limit'):
      L=trend&micro&(df.m_atr_percentile>=atr_min)
      if lim_mode=='limit': L=L&(df.m_close>df.m_ema21)
      r=ev(f'LONG {trend_name} {micro_name} atr>={atr_min} s{stop} t{tgt} {lim_mode}',[simulate(df,sig(L,'long',stop,tgt,lim_mode))])
      if r: rows.append(r)
x=pd.DataFrame(rows); x.to_csv('research/step9_eth_fut/data/explore_trend_results.csv',index=False)
print('evaluated',len(x),'positive',(x.net>0).sum())
print('\n=== SHORT top net ==='); print(x[x.name.str.startswith('SHORT')].sort_values('net',ascending=False).head(30).to_string(index=False))
print('\n=== LONG top net ==='); print(x[x.name.str.startswith('LONG')].sort_values('net',ascending=False).head(20).to_string(index=False))

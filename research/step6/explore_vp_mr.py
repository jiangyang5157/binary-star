import sys; sys.path.insert(0,'research/step6')
from lab import *
import pandas as pd, numpy as np
pd.set_option('display.width',280)
df=load(); SPLIT=pd.Timestamp('2026-09-01',tz='UTC').value//10**6; VAL=int(pd.Timestamp('2026-11-01',tz='UTC').value//10**6); FULL=10**18
df['up']=df.f_macro_trend_up.fillna(False).astype(bool); df['dn']=df.f_macro_trend_down.fillna(False).astype(bool); df['rng']=df.f_macro_trend_range.fillna(False).astype(bool); df['bull']=df.h_align=='bullish_stack'; df['bear']=df.h_align=='bearish_stack'
def sig(mask,side,stop,tgt,lim=False,limcol=None):
 x=df[mask]; e=x.e_open.to_numpy(); limarr=x[limcol].to_numpy() if lim else e; rd=stop*x.m_atr.to_numpy()
 d={'ts':x.ts.to_numpy(),'side':side,'sl':limarr-rd if side=='long' else limarr+rd,'tp':limarr+tgt*rd if side=='long' else limarr-tgt*rd}
 if lim: d.update({'limit':limarr,'pending_timeout_min':120})
 return pd.DataFrame(d)
def ev(tag,parts):
 parts=[p for p in parts if p is not None and len(p)]
 if not parts: return None
 tr=pd.concat(parts,ignore_index=True)
 if len(tr)<15: return None
 f=stats(tr); e=stats(tr,0,SPLIT); c=stats(tr,SPLIT,FULL); v=stats(tr,VAL,FULL)
 return {'name':tag,'n':f['n'],'net':f['net_r'],'avg':f['avg_r'],'win':f['win_rate'],'pf':f['pf'],'dd':f['max_dd_r'],'early_n':e.get('n',0),'early_net':e.get('net_r'),'cur_n':c.get('n',0),'cur_net':c.get('net_r'),'val_n':v.get('n',0),'val_net':v.get('net_r'),'long_n':f.get('long',{}).get('n',0),'long_net':f.get('long',{}).get('net_r'),'short_n':f.get('short',{}).get('n',0),'short_net':f.get('short',{}).get('net_r')}
rows=[]
# bases: macro up, bull_stack, range, all
for bname,base in [('up',df.up),('bull',df.bull),('rng',df.rng),('all',pd.Series(True,index=df.index)),('up_or_bull',df.up|df.bull)]:
 for touch in (0.0,0.25,0.5):
  # VAH rejection short: high touches VAH, close below VAH & above VAL
  S0=base & (df.m_high>=df.h_vah-touch*df.m_atr) & (df.m_close<df.h_vah) & (df.m_close>df.h_val)
  # VAL reclaim long: low touches VAL, close above VAL & below VAH
  L0=base & (df.m_low<=df.h_val+touch*df.m_atr) & (df.m_close>df.h_val) & (df.m_close<df.h_vah)
  for atr_min in (0,30,50,60):
   for stop in (1.0,1.5,2.0,3.0,5.0):
    for tgt in (0.5,0.8,1.0,1.5,2.0,3.0,4.0,6.0,20.0):
     for T in (48,72):
      S=S0&(df.m_atr_percentile>=atr_min); L=L0&(df.m_atr_percentile>=atr_min)
      r=ev(f'VP {bname} touch{touch} atr>={atr_min} s{stop} t{tgt} T{T}',[simulate(df,sig(S,'short',stop,tgt),timeout=T*4),simulate(df,sig(L,'long',stop,tgt),timeout=T*4)])
      if r: rows.append(r)
x=pd.DataFrame(rows); x.to_csv('research/step6/data/explore_vp_mr_results.csv',index=False)
print('evaluated',len(x),'positive',(x.net>0).sum()); print(x.sort_values('net',ascending=False).head(30).to_string(index=False))

import sys; sys.path.insert(0,'research/step9_eth_fut')
from lab import simulate, stats
import pandas as pd, numpy as np
pd.set_option('display.width',300)
df=pd.read_pickle('research/step9_eth_fut/data/eth_fut_long_features.pkl').sort_values('ts').reset_index(drop=True)
TRAIN=pd.Timestamp('2024-01-01',tz='UTC').value//10**6; FULL=10**18
def sig(mask,stop,tgt):
 x=df[mask]; e=x.e_open.to_numpy(); rd=stop*x.m_atr.to_numpy(); return pd.DataFrame({'ts':x.ts.to_numpy(),'side':'long','sl':e-rd,'tp':e+tgt*rd})
def st(tr,lo=0,hi=FULL):
 if tr is None or len(tr)==0 or 'entry_ts' not in tr.columns: return {'n':0}
 r=tr[(tr.entry_ts>=lo)&(tr.entry_ts<hi)]; s=stats(r) if len(r) else {'n':0}; return {'n':s['n'],'net':s.get('net_r'),'avg':s.get('avg_r'),'pf':s.get('pf'),'dd':s.get('max_dd_r')}
rows=[]
def run(tag,mask,stop,tgt):
 tr=simulate(df,sig(mask,stop,tgt),timeout=10**9)
 if len(tr)<15: return
 f=st(tr); trn=st(tr,0,TRAIN); oos=st(tr,TRAIN,FULL)
 rows.append({'name':tag,'n':f['n'],'net':f['net'],'avg':f['avg'],'pf':f['pf'],'dd':f['dd'],'trn_n':trn['n'],'trn_net':trn.get('net'),'oos_n':oos['n'],'oos_net':oos.get('net')})
d_bull=df.d_align=='bullish_stack'; h_bull=df.h_align=='bullish_stack'; f4_bull=df.f4_align=='bullish_stack'
for rname,reg in [('h',h_bull),('d',d_bull),('f4',f4_bull)]:
 for micro in ('below21','below55'):
  mm=(df.m_close<df.m_ema21) if micro=='below21' else (df.m_close<df.m_ema55)
  for rsi in ('none','<40','<50'):
   rb=pd.Series(True,index=df.index)
   if rsi=='<40': rb=df.m_rsi14<40
   if rsi=='<50': rb=df.m_rsi14<50
   for atr in (40,60):
    base=reg&mm&rb&(df.m_atr_percentile>=atr)
    for stop in (2.0,2.5,3.0,3.5):
     for tgt in (4.0,6.0,8.0,12.0):
      run(f'PB {rname} {micro} rsi{rsi} atr{atr} s{stop} t{tgt}',base,stop,tgt)
for n in (40,96):
 hi=df.m_high.rolling(n).max().shift(1)
 for atr in (40,60):
  base=(df.m_close>hi)&(df.m_atr_percentile>=atr)
  for stop in (2.0,2.5,3.0,3.5):
   for tgt in (4.0,6.0,8.0,12.0):
    run(f'BRK any n{n} atr{atr} s{stop} t{tgt}',base,stop,tgt)
x=pd.DataFrame(rows); x.to_csv('research/step9_eth_fut/data/explore_long_tight_results.csv',index=False)
y=x[(x.trn_net>0)&(x.oos_net>0)].copy(); y['keep']=y[['trn_net','oos_net']].min(axis=1)
print('evaluated',len(x),'both',len(y)); print(y.sort_values('keep',ascending=False).head(25).to_string(index=False)); print('\nTop net'); print(x.sort_values('net',ascending=False).head(20).to_string(index=False))

import sys; sys.path.insert(0,'research/step9_eth_fut')
from lab import simulate, stats
import pandas as pd, numpy as np
pd.set_option('display.width',320)
df=pd.read_pickle('research/step9_eth_fut/data/eth_fut_long_features.pkl').sort_values('ts').reset_index(drop=True)
TRAIN=pd.Timestamp('2024-01-01',tz='UTC').value//10**6; OOS=TRAIN; RECENT=pd.Timestamp('2025-01-01',tz='UTC').value//10**6; FULL=10**18
def sig(mask,stop,tgt):
 x=df[mask]; e=x.e_open.to_numpy(); rd=stop*x.m_atr.to_numpy()
 return pd.DataFrame({'ts':x.ts.to_numpy(),'side':'long','sl':e-rd,'tp':e+tgt*rd})
def st(tr,lo=0,hi=FULL):
 if tr is None or len(tr)==0 or 'entry_ts' not in tr.columns: return {'n':0}
 r=tr[(tr.entry_ts>=lo)&(tr.entry_ts<hi)]
 if len(r)==0: return {'n':0}
 s=stats(r); return {'n':s['n'],'net':s['net_r'],'avg':s['avg_r'],'win':s['win_rate'],'pf':s['pf'],'dd':s['max_dd_r']}
def ev(tag,tr):
 f=st(tr); a=st(tr,0,TRAIN); b=st(tr,TRAIN,FULL); c=st(tr,RECENT,FULL)
 if f['n']<15: return None
 return {'name':tag,'n':f['n'],'net':f['net'],'avg':f['avg'],'win':f['win'],'pf':f['pf'],'dd':f['dd'],'trn_n':a['n'],'trn_net':a.get('net'),'oos_n':b['n'],'oos_net':b.get('net'),'rec_n':c['n'],'rec_net':c.get('net')}
rows=[]
def run(tag,mask,stop,tgt):
 r=ev(tag,simulate(df,sig(mask,stop,tgt),timeout=10**9))
 if r: rows.append(r)
# regimes
d_bull=df.d_align=='bullish_stack'; f4_bull=df.f4_align=='bullish_stack'; h_bull=df.h_align=='bullish_stack'
# 1 Bull pullback: daily bull + micro below EMA21/55; limit EMA21 in lab? use market first (conservative); optional limit later via sig? skip limit for scan
for rname,reg in [('d',d_bull),('d+h',d_bull&h_bull),('f4',f4_bull),('h',h_bull)]:
 for micro in ('below21','below55'):
  mm=(df.m_close<df.m_ema21) if micro=='below21' else (df.m_close<df.m_ema55)
  for rsi in ('none','<50','<40'):
   rb=pd.Series(True,index=df.index)
   if rsi=='<50': rb=df.m_rsi14<50
   if rsi=='<40': rb=df.m_rsi14<40
   for atr in (0,40,60):
    base=reg&mm&rb&(df.m_atr_percentile>=atr)
    for stop in (4.0,5.0,6.0):
     for tgt in (4.0,6.0,8.0,12.0):
      run(f'PB {rname} {micro} rsi{rsi} atr{atr} s{stop} t{tgt}',base,stop,tgt)
# 2 Bull breakout: close > prior high over N bars; optional daily/f4 bull; ATR/vol
for rname,reg in [('d',d_bull),('f4',f4_bull),('any',pd.Series(True,index=df.index))]:
 for n in (40,96,192):
  hi=df.m_high.rolling(n).max().shift(1)
  for vol in (0,1.2):
   vb=df.m_vol_ratio>=vol if vol else pd.Series(True,index=df.index)
   for atr in (40,60):
    base=reg&(df.m_close>hi)&vb&(df.m_atr_percentile>=atr)
    for stop in (4.0,5.0):
     for tgt in (4.0,6.0,8.0,12.0):
      run(f'BRK {rname} n{n} vol{vol} atr{atr} s{stop} t{tgt}',base,stop,tgt)
# 3 Capitulation: oversold + CLV; optional daily not bearish/bull
for rname,reg in [('any',pd.Series(True,index=df.index)),('notbear',df.d_align!='bearish_stack'),('d',d_bull)]:
 for rsi in (25,30):
  for clv in (0.3,0.5):
   for atr in (40,60):
    base=reg&(df.m_rsi14<rsi)&(df.m_clv>clv)&(df.m_atr_percentile>=atr)
    for stop in (4.0,5.0):
     for tgt in (2.0,3.0,4.0):
      run(f'CAP {rname} rsi{rsi} clv{clv} atr{atr} s{stop} t{tgt}',base,stop,tgt)
# 4 Long mean reversion: below VWAP / prior day low sweep; optional bull/any
for rname,reg in [('any',pd.Series(True,index=df.index)),('notbear',df.d_align!='bearish_stack'),('d',d_bull)]:
 for base_name,bb in [('vwap',df.m_vwap24_dist_atr<-1.5),('pd', (df.m_low<df.pd_low)&(df.m_close>df.pd_low))]:
  for atr in (40,60):
   base=reg&bb&(df.m_atr_percentile>=atr)
   for stop in (4.0,5.0):
    for tgt in (2.0,3.0,4.0):
     run(f'MR {base_name} {rname} atr{atr} s{stop} t{tgt}',base,stop,tgt)
x=pd.DataFrame(rows); x.to_csv('research/step9_eth_fut/data/explore_long_regime_results.csv',index=False)
print('evaluated',len(x)); print('both train+oos positive',len(x[(x.trn_net>0)&(x.oos_net>0)]))
y=x[(x.trn_net>0)&(x.oos_net>0)].copy(); y['min_net']=y[['trn_net','oos_net']].min(axis=1)
print('\n=== train+oos positive top min_net ==='); print(y.sort_values('min_net',ascending=False).head(30).to_string(index=False))
print('\n=== top full net (all) ==='); print(x.sort_values('net',ascending=False).head(20).to_string(index=False))
print('\n=== top OOS net ==='); print(x[x.oos_n>=10].sort_values('oos_net',ascending=False).head(20).to_string(index=False))

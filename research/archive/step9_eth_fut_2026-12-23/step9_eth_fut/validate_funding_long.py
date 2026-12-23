import sys; sys.path.insert(0,'research/step9_eth_fut')
from lab import simulate, stats
import pandas as pd, numpy as np
pd.set_option('display.width',300)
df=pd.read_pickle('research/step9_eth_fut/data/eth_fut_long_features.pkl').sort_values('ts').reset_index(drop=True)
fr=pd.read_json('data/research/eth_fut_15m_2020_2026/ETHUSDT/history/derived/funding_rate.jsonl',lines=True).sort_values('ts')
fr['f_pct90']=fr.funding_rate.rolling(90).rank(pct=True)*100; fr['f_z90']=(fr.funding_rate-fr.funding_rate.rolling(90).mean())/fr.funding_rate.rolling(90).std()
df=pd.merge_asof(df.sort_values('ts'),fr[['ts','funding_rate','f_pct90','f_z90']].sort_values('ts'),on='ts',direction='backward')
def run(mode='pct90',thr=85,atr_min=60,stop=2.5,tgt=8):
 b=(df.h_align=='bearish_stack')&(df.m_atr_percentile>=atr_min)
 b &= ((df.f_pct90>thr) if mode=='pct90' else (df.f_z90>thr))
 b &= (tgt*stop*df.m_atr/df.m_close*100 <= 20.0)
 x=df[b]; e=x.e_open.to_numpy(); rd=stop*x.m_atr.to_numpy(); sig=pd.DataFrame({'ts':x.ts.to_numpy(),'side':'short','sl':e+rd,'tp':e-tgt*rd})
 tr=simulate(df,sig,timeout=10**9)
 return tr
tr=run(); print('n',len(tr))
SPLIT=pd.Timestamp('2024-01-01',tz='UTC').value//10**6; REC=pd.Timestamp('2025-01-01',tz='UTC').value//10**6; FULL=10**18
def s(tag,sub):
 if len(sub)==0: print(tag,'n=0'); return
 st=stats(sub); print(f'{tag:10s} n={st["n"]:3d} net={st["net_r"]:+7.2f} avg={st["avg_r"]:+.3f} win={st["win_rate"]*100:.1f}% pf={st["pf"] or 0:.2f} dd={st["max_dd_r"]:.2f}')
s('full',tr); s('train2020-23',tr[tr.entry_ts<SPLIT]); s('OOS2024-26',tr[tr.entry_ts>=SPLIT]); s('recent2025+',tr[tr.entry_ts>=REC])
print('\nby year:')
tr['year']=pd.to_datetime(tr.entry_ts,unit='ms',utc=True).dt.year
for y,g in tr.groupby('year'): s(str(y),g)
print('\nby quarter:')
tr['q']=pd.to_datetime(tr.entry_ts,unit='ms',utc=True).dt.tz_convert(None).dt.to_period('Q').astype(str)
for q,g in tr.groupby('q'): s(q,g)
# bootstrap full/train/oos
for tag,sub in [('full',tr),('train',tr[tr.entry_ts<SPLIT]),('oos',tr[tr.entry_ts>=SPLIT])]:
 if len(sub): p=sub.pnl_r.to_numpy(); rng=np.random.default_rng(7); m=np.mean(rng.choice(p,size=(2000,len(p)),replace=True),axis=1); print(tag,'boot p05',round(float(np.quantile(m,.05)),3))

#!/usr/bin/env python3
"""Long-history causal ETH spot features for long-only research (2019-01..2026-12).
Uses prior CLOSED 1h/4h/daily bars for macro regime; 15m current bar for micro.
"""
from pathlib import Path
import pandas as pd, numpy as np, json
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'research/step9_eth_fut/data/eth_fut_long_features.pkl'
START=int(pd.Timestamp('2019-01-01',tz='UTC').value//10**6)
END=int(pd.Timestamp('2026-12-19 21:00',tz='UTC').value//10**6)

def ema(s,n): return s.ewm(span=n,adjust=False).mean()
def rsi(s,n=14):
 d=s.diff(); up=d.clip(lower=0); dn=-d.clip(upper=0); rs=up.ewm(alpha=1/n,adjust=False).mean()/(dn.ewm(alpha=1/n,adjust=False).mean()+1e-12); return 100-100/(1+rs)
def adx(df,n=14):
 up=df.high.diff(); dn=-df.low.diff(); plus=up.where((up>dn)&(up>0),0.0).ewm(alpha=1/n,adjust=False).mean(); minus=dn.where((dn>up)&(dn>0),0.0).ewm(alpha=1/n,adjust=False).mean(); pdi=100*plus/(plus+minus); mdi=100*minus/(plus+minus); dx=100*(pdi-mdi).abs()/(pdi+mdi); return dx.ewm(alpha=1/n,adjust=False).mean(),pdi,mdi
def atr(df,n=14): return pd.concat([df.high-df.low,(df.high-df.close.shift()).abs(),(df.low-df.close.shift()).abs()],axis=1).max(axis=1).rolling(n).mean()
def block(df,prefix,keep_ts=True):
 c,h,l=df.close,df.high,df.low; a=atr(df); r=rsi(c); ad,pdi,mdi=adx(df)
 b=pd.DataFrame({'ts':df.ts.to_numpy()})
 for n in (8,20,21,50,55,200): b[f'{prefix}_ema{n}']=ema(c,n).to_numpy()
 b[f'{prefix}_close']=c.to_numpy(); b[f'{prefix}_high']=h.to_numpy(); b[f'{prefix}_low']=l.to_numpy(); b[f'{prefix}_volume']=df.volume.to_numpy()
 b[f'{prefix}_atr']=a.to_numpy(); b[f'{prefix}_atr_pct']=(a/c*100).to_numpy(); b[f'{prefix}_rsi14']=r.to_numpy(); b[f'{prefix}_adx']=ad.to_numpy(); b[f'{prefix}_plus_di']=pdi.to_numpy(); b[f'{prefix}_minus_di']=mdi.to_numpy()
 b[f'{prefix}_clv']=((c-l)/(h-l).replace(0,np.nan)).fillna(.5).to_numpy()
 b[f'{prefix}_vol_ratio']=(df.volume/df.volume.rolling(20).mean()).to_numpy()
 vals=[b[f'{prefix}_ema{n}'] for n in (8,21,55,200)]; bull=np.ones(len(b),dtype=bool); bear=np.ones(len(b),dtype=bool)
 for i in range(3): bull &= (vals[i]>vals[i+1]).to_numpy(); bear &= (vals[i]<vals[i+1]).to_numpy()
 b[f'{prefix}_align']=np.where(bull&(c.to_numpy()>vals[3].to_numpy()),'bullish_stack',np.where(bear&(c.to_numpy()<vals[3].to_numpy()),'bearish_stack','mixed'))
 return b

def resample(df,rule):
 return df.set_index('dt').resample(rule,label='left',closed='left').agg(open=('open','first'),high=('high','max'),low=('low','min'),close=('close','last'),volume=('volume','sum')).dropna().reset_index()

def main():
 raw=pd.DataFrame([json.loads(x) for x in open(ROOT/'data/research/eth_fut_15m_2020_2026/ETHUSDT/history/15m.jsonl')])
 raw=raw[(raw.open_time>=START)&(raw.open_time<=END)].sort_values('open_time').drop_duplicates('open_time').reset_index(drop=True)
 raw['dt']=pd.to_datetime(raw.open_time,unit='ms',utc=True); raw['ts']=raw.open_time.astype('int64')
 h1=pd.DataFrame([json.loads(x) for x in open(ROOT/'data/research/eth_fut_15m_2020_2026/ETHUSDT/history/1h.jsonl')])
 h1['dt']=pd.to_datetime(h1.open_time,unit='ms',utc=True); h1['ts']=h1.open_time.astype('int64')
 h1=h1[(h1.ts>=START-3*86400000)&(h1.ts<=END+86400000)].sort_values('ts').drop_duplicates('ts')
 # 15m features (current closed 15m bar)
 b15=block(raw,'m'); b15['dt']=raw.dt.to_numpy()
 # prior CLOSED 1h: shift features forward by 1 bar, aligned to next 15m open
 hf=block(h1,'h'); hf['ts']=h1.ts.to_numpy()+3600000
 # prior CLOSED 4h
 r4=resample(raw,'4h').rename(columns={'open_time':'open_time'}); r4['ts']=r4.dt.astype('int64')//10**6; r4['open']=r4.open
 f4=block(r4,'f4'); f4['ts']=r4.ts.to_numpy()+4*3600000
 # prior CLOSED daily
 rd=resample(raw,'1D'); rd['ts']=rd.dt.astype('int64')//10**6
 fd=block(rd,'d'); fd['ts']=rd.ts.to_numpy()+86400000
 # asof merge to 15m decision ts; exact ts for prior closed buckets (merge_asof backward)
 df=b15
 for name,tab in [('h',hf),('f4',f4),('d',fd)]:
  cols=['ts']+[c for c in tab.columns if c.startswith(name+'_')]
  df=pd.merge_asof(df.sort_values('ts'), tab[cols].sort_values('ts').drop_duplicates('ts'), on='ts', direction='backward')
 # 15m ATR percentile trailing 30d
 df['m_atr_percentile']=df.m_atr.rolling(240,min_periods=240).rank(pct=True)*100
 df['date']=df.dt.dt.strftime('%Y-%m-%d'); df['hour']=df.dt.dt.hour; df['dow']=df.dt.dt.dayofweek
 # prior day levels from completed UTC days
 day=df.groupby('date').agg(pd_high=('m_high','max'),pd_low=('m_low','min'),pd_close=('m_close','last')).shift(1).reset_index().rename(columns={'date':'prev_date'})
 df['prev_date']=(df.dt.dt.tz_convert(None)-pd.Timedelta(days=1)).dt.strftime('%Y-%m-%d'); df=df.merge(day,on='prev_date',how='left')
 df['m_vwap24']=(df.m_close*df.m_volume).rolling(96).sum()/df.m_volume.rolling(96).sum(); df['m_vwap24_dist_atr']=(df.m_close-df.m_vwap24)/df.m_atr
 # next 15m open bar for entry / simulation
 df['e_open']=raw.open.shift(-1).to_numpy(); df['e_high']=raw.high.shift(-1).to_numpy(); df['e_low']=raw.low.shift(-1).to_numpy(); df['e_close']=raw.close.shift(-1).to_numpy(); df['e_volume']=raw.volume.shift(-1).to_numpy()
 df=df.iloc[:-1].reset_index(drop=True); df.to_pickle(OUT)
 print('saved',len(df),df.ts.min(),df.ts.max(),df.shape)

if __name__=='__main__': main()

#!/usr/bin/env python3
"""Lightweight ETH spot raw feature table (no observations needed) for early exploration."""
from pathlib import Path
import pandas as pd, numpy as np

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'research/step8_eth/data/eth_raw_features.pkl'

def _adx(df, n=14):
    h,l,c=df.high,df.low,df.close
    up=h.diff(); dn=-l.diff()
    plus=up.where((up>dn)&(up>0),0.0).ewm(alpha=1/n,adjust=False).mean()
    minus=dn.where((dn>up)&(dn>0),0.0).ewm(alpha=1/n,adjust=False).mean()
    pdi=100*plus/(plus+minus); mdi=100*minus/(plus+minus)
    dx=100*(pdi-mdi).abs()/(pdi+mdi)
    return dx.ewm(alpha=1/n,adjust=False).mean(),pdi,mdi

def _feat(df, pfx, tf_bar_ms):
    c,h,l=df.close,df.high,df.low
    out=pd.DataFrame({'ts':df.open_time.astype('int64').to_numpy()})
    out[f'{pfx}_open']=df.open.to_numpy(); out[f'{pfx}_high']=h.to_numpy(); out[f'{pfx}_low']=l.to_numpy(); out[f'{pfx}_close']=c.to_numpy(); out[f'{pfx}_volume']=df.volume.to_numpy()
    for n in (8,21,55,200): out[f'{pfx}_ema{n}']=c.ewm(span=n,adjust=False).mean().to_numpy()
    out[f'{pfx}_align']=np.where((out[f'{pfx}_ema21']>out[f'{pfx}_ema55'])&(out[f'{pfx}_ema55']>out[f'{pfx}_ema200']),'bullish_stack',
                                   np.where((out[f'{pfx}_ema21']<out[f'{pfx}_ema55'])&(out[f'{pfx}_ema55']<out[f'{pfx}_ema200']),'bearish_stack','mixed'))
    adx,pdi,mdi=_adx(df); out[f'{pfx}_adx']=adx.to_numpy(); out[f'{pfx}_plus_di']=pdi.to_numpy(); out[f'{pfx}_minus_di']=mdi.to_numpy()
    delta=c.diff(); up=delta.clip(lower=0); dn=-delta.clip(upper=0); rs=up.ewm(alpha=1/14,adjust=False).mean()/dn.ewm(alpha=1/14,adjust=False).mean(); out[f'{pfx}_rsi14']=100-100/(1+rs).to_numpy()
    # rsi formula above may be wrong due precedence? use series then assign
    rr=up.ewm(alpha=1/14,adjust=False).mean()/dn.ewm(alpha=1/14,adjust=False).mean(); out[f'{pfx}_rsi14']=(100-100/(1+rr)).to_numpy()
    tr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    atr=tr.ewm(alpha=1/14,adjust=False).mean(); out[f'{pfx}_atr']=atr.to_numpy(); out[f'{pfx}_atr_pct']=(atr/c*100).to_numpy()
    out[f'{pfx}_clv']=((c-l)/(h-l).replace(0,np.nan)).fillna(.5).to_numpy()
    out[f'{pfx}_vol_ratio']= (df.volume/df.volume.rolling(20).mean()).replace([np.inf,-np.inf],np.nan).to_numpy()
    return out

def main():
    raw=pd.read_json(ROOT/'data/research/eth_spot_15m_720d/ETHUSDT/history/15m.jsonl',lines=True).sort_values('open_time').drop_duplicates('open_time').reset_index(drop=True)
    h1=pd.read_json(ROOT/'data/research/eth_spot_15m_720d/ETHUSDT/history/1h.jsonl',lines=True).sort_values('open_time').drop_duplicates('open_time').reset_index(drop=True)
    m=_feat(raw,'m',900000); h=_feat(h1,'h',3600000)
    df=m.merge(h,left_on='ts',right_on='ts',how='left')  # same ts open; macro h at open (partial) - exploration only; final obs will be exact
    # ATR percentile over trailing 30d (2880 bars)
    df['m_atr_percentile']=(df.m_atr_pct.rolling(2880,min_periods=200).rank(pct=True)*100)
    # daily prior levels from completed UTC days
    d=pd.to_datetime(df.ts,unit='ms',utc=True); df['date']=d.dt.strftime('%Y-%m-%d'); df['hour']=d.dt.hour; df['quarter']=d.dt.tz_convert(None).dt.to_period('Q').astype(str)
    day=df.groupby('date').agg(pd_high=('m_high','max'),pd_low=('m_low','min'),pd_close=('m_close','last')).shift(1).reset_index().rename(columns={'date':'prev_date'})
    df['prev_date']=(d.dt.tz_convert(None)-pd.Timedelta(days=1)).dt.strftime('%Y-%m-%d'); df=df.merge(day,left_on='prev_date',right_on='prev_date',how='left')
    # simple prior day VP proxies from 1h (volume-weighted 20/80) not exact; pd_vah/pd_val from daily high/low for now
    df['pd_vah']=df['pd_high']; df['pd_val']=df['pd_low']
    df['m_vwap24']= (df.m_close*df.m_volume).rolling(96).sum()/df.m_volume.rolling(96).sum(); df['m_vwap24_dist_atr']=(df.m_close-df.m_vwap24)/df.m_atr
    df['e_open']=raw.open.shift(-1).to_numpy(); df['e_high']=raw.high.shift(-1).to_numpy(); df['e_low']=raw.low.shift(-1).to_numpy(); df['e_close']=raw.close.shift(-1).to_numpy(); df['e_volume']=raw.volume.shift(-1).to_numpy()
    df=df.iloc[:-1].reset_index(drop=True)
    df.to_pickle(OUT); print('saved',len(df),df.shape,'to',OUT)

if __name__=='__main__': main()

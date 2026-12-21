import pandas as pd, numpy as np, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'research/step9_eth_fut'))
from lab import load
df=load().sort_values('ts').reset_index(drop=True)
fr=pd.read_json(ROOT/'data/research/eth_fut_15m_720d/ETHUSDT/history/derived/funding_rate.jsonl',lines=True).sort_values('ts')
fr['funding_rate']=fr.funding_rate.astype(float); fr['f_z90']=(fr.funding_rate-fr.funding_rate.rolling(90).mean())/fr.funding_rate.rolling(90).std(); fr['f_pct90']=fr.funding_rate.rolling(90).rank(pct=True)*100; fr['f_high']=fr.funding_rate>=fr.funding_rate.rolling(90).quantile(.9); fr['f_low']=fr.funding_rate<=fr.funding_rate.rolling(90).quantile(.1)
df=pd.merge_asof(df.sort_values('ts'),fr[['ts','funding_rate','f_z90','f_pct90','f_high','f_low']].sort_values('ts'),on='ts',direction='backward')
df.to_pickle(ROOT/'research/step9_eth_fut/data/eth_fut_funding_features.pkl'); print('saved',len(df),df.funding_rate.notna().sum(),df.funding_rate.describe().to_dict())

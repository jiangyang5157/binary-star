#!/usr/bin/env python3
"""Early ETH raw-feature lab (15m features only; final Gate uses exact observations)."""
from __future__ import annotations
from pathlib import Path
import pandas as pd
from lab import simulate, stats, fmt
ROOT=Path(__file__).resolve().parents[2]
def load():
    df=pd.read_pickle(ROOT/'research/step8_eth/data/eth_raw_features.pkl').sort_values('ts').reset_index(drop=True)
    return df

def sim(df, mask, side, stop, tgt, *, limit=None, timeout=10**9):
    x=df[mask]
    if len(x)==0: return pd.DataFrame()
    if limit is None:
        e=x['e_open'].to_numpy(); lim=None
    else:
        e=x['m_ema21'].to_numpy() if limit=='ema21' else x['e_open'].to_numpy(); lim=e
    rd=stop*x['m_atr'].to_numpy()
    sl=e-rd if side=='long' else e+rd
    tp=e+tgt*rd if side=='long' else e-tgt*rd
    sig=pd.DataFrame({'ts':x.ts.to_numpy(),'side':side,'sl':sl,'tp':tp,'branch':side})
    if lim is not None: sig['limit']=lim; sig['pending_timeout_min']=120
    return simulate(df,sig,timeout=timeout)

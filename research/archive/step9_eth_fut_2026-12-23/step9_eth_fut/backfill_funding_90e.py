#!/usr/bin/env python3
"""Backfill additive observation fields percentile_90e / z_90e from funding history."""
import glob,json,statistics
from pathlib import Path
import pandas as pd
files=sorted(glob.glob('data/research/eth_fut_15m_720d/ETHUSDT/observation/*.json'))
fr=pd.read_json('data/research/eth_fut_15m_720d/ETHUSDT/history/derived/funding_rate.jsonl',lines=True).sort_values('ts')
frows=[(int(t),float(v)) for t,v in zip(fr.ts,fr.funding_rate)]
ptr=0; vals=[]; n=0
for i,f in enumerate(files):
 o=json.load(open(f)); ts=int(o['ts']); pos=(o.get('positioning') or {}).get('funding_rate') or {}; last=pos.get('last'); lts=pos.get('last_ts')
 while ptr<len(frows) and frows[ptr][0]<=ts:
  vals.append(frows[ptr][1]); ptr+=1
 ev=vals[-90:]
 if len(ev)>=90 and last is not None:
  pct=sum(1 for v in ev if v<=float(last))/len(ev)*100.0
  mu=statistics.mean(ev); sd=statistics.pstdev(ev); z=(float(last)-mu)/sd if sd>0 else None
  pos['percentile_90e']=round(pct,6); pos['z_90e']=round(z,6) if z is not None else None
 else:
  pos['percentile_90e']=None; pos['z_90e']=None
 o.setdefault('positioning',{})['funding_rate']=pos
 with open(f,'w') as w: json.dump(o,w)
 if (i+1)%10000==0: print(i+1,flush=True)
print('done',len(files))

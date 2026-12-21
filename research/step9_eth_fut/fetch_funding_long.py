#!/usr/bin/env python3
import json,time,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]; OUT=ROOT/'data/research/eth_fut_15m_2020_2026/ETHUSDT/history/derived'; OUT.mkdir(parents=True,exist_ok=True)
START=1577836800000; END=1797714000000
def get(u):
 for i in range(5):
  try:
   with urllib.request.urlopen(u,timeout=25) as r: return json.load(r)
  except Exception:
   if i==4: raise
   time.sleep(1+i)
rows=[]; start=START
while start<=END:
 batch=get(f'https://fapi.binance.com/fapi/v1/fundingRate?symbol=ETHUSDT&startTime={start}&endTime={END}&limit=1000')
 if not batch: break
 rows.extend(batch); last=max(int(x['fundingTime']) for x in batch)
 if last<=start: break
 start=last+1
 if len(batch)<1000: break
by={int(x['fundingTime']):{'ts':int(x['fundingTime']),'funding_rate':float(x['fundingRate'])} for x in rows}
with (OUT/'funding_rate.jsonl').open('w') as f:
 for t in sorted(by): f.write(json.dumps(by[t])+'\n')
print('funding long rows',len(by),min(by),max(by))

#!/usr/bin/env python3
"""Fetch ETHUSDT USD-M funding-rate history for the 720d research window (public REST)."""
import json, time, urllib.request, urllib.parse
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]; OUT=ROOT/'data/research/eth_fut_15m_720d/ETHUSDT/history/derived'; OUT.mkdir(parents=True,exist_ok=True)
START=1735171200000; END=1797714000000
def get(url):
 for i in range(4):
  try:
   with urllib.request.urlopen(url,timeout=20) as r: return json.load(r)
  except Exception as e:
   if i==3: raise
   time.sleep(1+i)
rows=[]; start=START
while start<=END:
 q=urllib.parse.urlencode({'symbol':'ETHUSDT','fundingRate':''}) if False else None
 u=f'https://fapi.binance.com/fapi/v1/fundingRate?symbol=ETHUSDT&startTime={start}&endTime={END}&limit=1000'
 batch=get(u)
 if not batch: break
 rows.extend(batch); last=max(int(x['fundingTime']) for x in batch)
 if last<=start: break
 start=last+1
 if len(batch)<1000: break
by={}
for x in rows:
 ts=int(x['fundingTime']); by[ts]={'ts':ts,'funding_rate':float(x['fundingRate'])}
with (OUT/'funding_rate.jsonl').open('w') as f:
 for ts in sorted(by): f.write(json.dumps(by[ts])+'\n')
print('funding rows',len(by),'range',min(by) if by else None,max(by) if by else None)

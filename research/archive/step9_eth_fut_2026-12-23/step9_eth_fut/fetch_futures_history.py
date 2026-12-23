#!/usr/bin/env python3
"""Fetch ETHUSDT USD-M futures 15m/1h from Binance Vision into isolated research root.
Futures klines + futures-derived features; execution remains Spot Margin (known basis).
"""
from __future__ import annotations
import csv, io, json, zipfile, urllib.request, datetime as dt
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'data/research/eth_fut_15m_720d'/'ETHUSDT'/'history'
START=int(dt.datetime(2024,12,26,tzinfo=dt.timezone.utc).timestamp()*1000)
END=int(dt.datetime(2026,12,19,21,0,tzinfo=dt.timezone.utc).timestamp()*1000)  # inclusive last bar open
BASE='https://data.binance.vision/data/futures/um'

def months(start,end):
    y,m=start.year,start.month
    while (y,m)<=(end.year,end.month):
        yield y,m
        m+=1
        if m==13: y+=1; m=1

def days(start,end):
    d=start
    while d<=end:
        yield d
        d+=dt.timedelta(days=1)

def fetch(url):
    req=urllib.request.Request(url,headers={'User-Agent':'binary-star-research/1.0'})
    with urllib.request.urlopen(req,timeout=60) as r: return r.read()

def parse_csv(text):
    rows=list(csv.reader(io.StringIO(text)))
    out=[]
    for r in rows:
        if not r: continue
        try:
            ot=int(r[0]);
            if ot>10**14: ot//=1000  # Vision sometimes uses microseconds
        except Exception:
            continue  # header or malformed
        out.append((ot, r))
    return out

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    for iv in ('15m','1h'):
        got={}
        # monthly
        for y,m in months(dt.datetime(2024,12,1),dt.datetime(2026,11,1)):
            url=f'{BASE}/monthly/klines/ETHUSDT/{iv}/ETHUSDT-{iv}-{y:04d}-{m:02d}.zip'
            try: data=fetch(url)
            except Exception as e: print('MISS monthly',iv,y,m,e); continue
            z=zipfile.ZipFile(io.BytesIO(data)); name=z.namelist()[0]; txt=z.read(name).decode()
            for ot,r in parse_csv(txt):
                if START<=ot<=END: got[ot]=r
            print('monthly',iv,y,m,'rows',len(got))
        # daily for Dec 2026 (monthly not yet published)
        for d in days(dt.datetime(2026,12,1),dt.datetime(2026,12,19)):
            url=f'{BASE}/daily/klines/ETHUSDT/{iv}/ETHUSDT-{iv}-{d:%Y-%m-%d}.zip'
            try: data=fetch(url)
            except Exception as e: print('MISS daily',iv,d.date(),e); continue
            z=zipfile.ZipFile(io.BytesIO(data)); name=z.namelist()[0]; txt=z.read(name).decode()
            for ot,r in parse_csv(txt):
                if START<=ot<=END: got[ot]=r
        rows=[]
        for ot in sorted(got):
            r=got[ot]
            # spot Vision columns: open_time,open,high,low,close,volume,close_time,quote_volume,count,taker_buy_base,taker_buy_quote,ignore
            rows.append({'open_time':ot,'open':float(r[1]),'high':float(r[2]),'low':float(r[3]),'close':float(r[4]),'volume':float(r[5]),'close_time':int(r[6]) if int(r[6])<10**14 else int(r[6])//1000,'quote_volume':float(r[7]),'trades':int(float(r[8])),'taker_buy_base':float(r[9]),'taker_buy_quote':float(r[10])})
        p=OUT/f'{iv}.jsonl'
        with p.open('w',encoding='utf-8') as f:
            for r in rows: f.write(json.dumps(r)+'\n')
        print('WROTE',iv,len(rows),rows[0]['open_time'] if rows else None,rows[-1]['open_time'] if rows else None)

if __name__=='__main__': main()

import sys; sys.path.insert(0,'research/step9_eth_fut')
from lab import simulate, stats
import pandas as pd, numpy as np
pd.set_option('display.width',330)
df=pd.read_pickle('research/step9_eth_fut/data/eth_fut_funding_features.pkl').sort_values('ts').reset_index(drop=True)
FULL=10**18; SPLIT=pd.Timestamp('2026-09-01',tz='UTC').value//10**6; VAL=int(pd.Timestamp('2026-11-01',tz='UTC').value//10**6)
def trend(mode):
 e8,e21,e55=df.h_ema8,df.h_ema21,df.h_ema55; c=df.h_close; s8,s21,s55=df.h_ema8_slope,df.h_ema21_slope,df.h_ema55_slope
 if mode=='ma2': return e21>e55, e21<e55
 if mode=='ma2_px55': return (e21>e55)&(c>e55), (e21<e55)&(c<e55)
 if mode=='ma3': return (e8>e21)&(e21>e55), (e8<e21)&(e21<e55)
 if mode=='ma3_px55': return (e8>e21)&(e21>e55)&(c>e55), (e8<e21)&(e21<e55)&(c<e55)
 if mode=='ma2_slope': return (e21>e55)&(s21>0)&(s55>0), (e21<e55)&(s21<0)&(s55<0)
 if mode=='ma3_slope': return (e8>e21)&(e21>e55)&(s8>0)&(s21>0)&(s55>0), (e8<e21)&(e21<e55)&(s8<0)&(s21<0)&(s55<0)
 raise ValueError(mode)
def sess(name):
 h=df.hour; w=df.dow<5
 return {'all':pd.Series(True,index=df.index),'weekday':w,'london_ny':w&(h>=7)&(h<21),'ny_overlap':w&(h>=12)&(h<17),'asia':w&(h>=0)&(h<7)}[name]
def met(tr,lo=0,hi=FULL,side=None):
 if tr is None or len(tr)==0 or 'entry_ts' not in tr.columns: return {'n':0}
 r=tr[(tr.entry_ts>=lo)&(tr.entry_ts<hi)]
 if side is not None: r=r[r.side==side]
 if len(r)==0: return {'n':0}
 s=stats(r); return {'n':s['n'],'net':s['net_r'],'avg':s['avg_r'],'win':s['win_rate'],'pf':s['pf'],'dd':s['max_dd_r']}
def add(rows,family,cfg,tr):
 f=met(tr); e=met(tr,0,SPLIT); c=met(tr,SPLIT,FULL); v=met(tr,VAL,FULL); l=met(tr,side='long'); s=met(tr,side='short')
 rows.append({**cfg,'family':family,'n':f.get('n',0),'net':f.get('net',0),'avg':f.get('avg',0),'win':f.get('win',0),'pf':f.get('pf',0),'dd':f.get('dd',0),'early_net':e.get('net',0),'cur_net':c.get('net',0),'val_net':v.get('net',0),'val_n':v.get('n',0),'long_n':l.get('n',0),'long_net':l.get('net',0),'short_n':s.get('n',0),'short_net':s.get('net',0)})
def mk(mask,side,stop,tgt,limit=None):
 x=df[mask]; e=x.e_open.to_numpy() if limit is None else x.m_ema21.to_numpy(); rd=stop*x.m_atr.to_numpy(); d={'ts':x.ts.to_numpy(),'side':side,'sl':e-rd if side=='long' else e+rd,'tp':e+tgt*rd if side=='long' else e-tgt*rd}
 if limit is not None: d.update({'limit':e,'pending_timeout_min':120})
 return pd.DataFrame(d)
rows=[]
# F1 breakout
for mode in ('ma2','ma2_px55','ma3','ma3_px55','ma2_slope','ma3_slope'):
    bull,bear=trend(mode)
    for sn in ('all','weekday','london_ny','ny_overlap','asia'):
        ss=sess(sn)
        for n in (20,40,96):
            hi=df.m_high.rolling(n).max().shift(1); lo=df.m_low.rolling(n).min().shift(1)
            for atr in (20,40,60):
                for vr in (0,1.2):
                    bl=bull&ss&(df.m_close>hi)&(df.m_atr_percentile>=atr); bs=bear&ss&(df.m_close<lo)&(df.m_atr_percentile>=atr)
                    if vr: bl&=df.m_vol_ratio>=vr; bs&=df.m_vol_ratio>=vr
                    for stop,tgt in ((2,3),(3,4),(4,6),(5,8)):
                        tr=simulate(df,pd.concat([mk(bl,'long',stop,tgt),mk(bs,'short',stop,tgt)],ignore_index=True),timeout=10**9)
                        add(rows,'BRK',{'mode':mode,'session':sn,'lookback':n,'atr_min':atr,'vol_ratio':vr,'stop':stop,'tgt':tgt},tr)
# F2 pullback limit EMA21
for mode in ('ma2','ma2_px55','ma3','ma3_px55'):
    bull,bear=trend(mode)
    for sn in ('all','weekday','london_ny','ny_overlap','asia'):
        ss=sess(sn)
        for atr in (20,40,60):
            for rsi in (50,55):
                for vp in ('none','poc'):
                    bl=bull&ss&(df.m_atr_percentile>=atr)&(df.m_rsi14<rsi)&(df.m_close>df.m_ema21)
                    bs=bear&ss&(df.m_atr_percentile>=atr)&(df.m_rsi14>(100-rsi))&(df.m_close<df.m_ema21)
                    if vp=='poc': bl&=df.m_close>=df.m_poc; bs&=df.m_close<=df.m_poc
                    for stop,tgt in ((2,3),(3,4),(4,6)):
                        tr=simulate(df,pd.concat([mk(bl,'long',stop,tgt,limit='e21'),mk(bs,'short',stop,tgt,limit='e21')],ignore_index=True),timeout=10**9)
                        add(rows,'PB',{'mode':mode,'session':sn,'atr_min':atr,'rsi':rsi,'vp':vp,'stop':stop,'tgt':tgt},tr)
# F3 PDVA
for mode in ('none','ma2','ma2_px55','ma3','ma3_px55'):
    if mode=='none': bull=bear=pd.Series(True,index=df.index)
    else: bull,bear=trend(mode)
    for sn in ('all','weekday','london_ny','ny_overlap','asia'):
        ss=sess(sn)
        for atr in (20,40,60):
            for stop,tgt in ((2.5,2),(3.5,3),(5,4)):
                bl=bull&ss&(df.m_atr_percentile>=atr)&(df.m_low<=df.pd_val)&(df.m_close>df.pd_val)
                bs=bear&ss&(df.m_atr_percentile>=atr)&(df.m_high>=df.pd_vah)&(df.m_close<df.pd_vah)
                tr=simulate(df,pd.concat([mk(bl,'long',stop,tgt),mk(bs,'short',stop,tgt)],ignore_index=True),timeout=10**9)
                add(rows,'PDVA',{'mode':mode,'session':sn,'atr_min':atr,'stop':stop,'tgt':tgt},tr)
# F4 funding extremes (ETH futures funding), no 200; context optional
for mode in ('none','ma2','ma2_px55'):
    if mode=='none': bull=bear=pd.Series(True,index=df.index)
    else: bull,bear=trend(mode)
    for sn in ('all','weekday','london_ny','ny_overlap','asia'):
        ss=sess(sn)
        for fthr in (85,90):
            for atr in (20,40,60):
                for stop,tgt in ((2.5,2),(3.5,3),(5,4)):
                    # high funding -> short; low funding (<= 10) -> long
                    bs=bear&ss&(df.f_pct90>fthr)&(df.m_atr_percentile>=atr)
                    bl=bull&ss&(df.f_pct90<=(100-fthr))&(df.m_atr_percentile>=atr)
                    tr=simulate(df,pd.concat([mk(bl,'long',stop,tgt),mk(bs,'short',stop,tgt)],ignore_index=True),timeout=10**9)
                    add(rows,'FUND',{'mode':mode,'session':sn,'fthr':fthr,'atr_min':atr,'stop':stop,'tgt':tgt},tr)
x=pd.DataFrame(rows); x.to_csv('research/step14_eth_reset/scan_results.csv',index=False); print('configs',len(x))
for fam in ('BRK','PB','PDVA','FUND'):
 y=x[x.family==fam].sort_values('net',ascending=False).head(15); print('\n===',fam,'top==='); print(y.to_string(index=False))

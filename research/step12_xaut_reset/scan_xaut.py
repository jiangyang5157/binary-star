import sys; sys.path.insert(0,'research/step6')
from lab import load, simulate, stats
import pandas as pd, numpy as np
pd.set_option('display.width',320)
df=load(); FULL=10**18; SPLIT=pd.Timestamp('2026-09-01',tz='UTC').value//10**6; VAL=int(pd.Timestamp('2026-11-01',tz='UTC').value//10**6)
# EMA21/55 default; EMA8 optional; 200 never used.
def trend(mode):
    e8,e21,e55=df.h_ema8,df.h_ema21,df.h_ema55; c=df.h_close
    s8,s21,s55=df.h_ema8_slope,df.h_ema21_slope,df.h_ema55_slope
    if mode=='ma2': return e21>e55, e21<e55
    if mode=='ma2_px55': return (e21>e55)&(c>e55), (e21<e55)&(c<e55)
    if mode=='ma3': return (e8>e21)&(e21>e55), (e8<e21)&(e21<e55)
    if mode=='ma3_px55': return (e8>e21)&(e21>e55)&(c>e55), (e8<e21)&(e21<e55)&(c<e55)
    if mode=='ma2_slope': return (e21>e55)&(s21>0)&(s55>0), (e21<e55)&(s21<0)&(s55<0)
    if mode=='ma3_slope': return (e8>e21)&(e21>e55)&(s8>0)&(s21>0)&(s55>0), (e8<e21)&(e21<e55)&(s8<0)&(s21<0)&(s55<0)
    raise ValueError(mode)
def sess(name):
    h=df.hour; w=df.dow<5
    if name=='all': return pd.Series(True,index=df.index)
    if name=='weekday': return w
    if name=='london_ny': return w&(h>=7)&(h<21)
    if name=='ny_overlap': return w&(h>=12)&(h<17)
    if name=='asia': return w&(h>=0)&(h<7)
    raise ValueError(name)
def mk(mask,side,stop,tgt,limit=None,pending=120):
    x=df[mask]; e=x.e_open.to_numpy() if limit is None else x.m_ema21.to_numpy(); rd=stop*x.m_atr.to_numpy()
    d={'ts':x.ts.to_numpy(),'side':side,'sl':e-rd if side=='long' else e+rd,'tp':e+tgt*rd if side=='long' else e-tgt*rd,'branch':side}
    if limit is not None: d.update({'limit':e,'pending_timeout_min':pending})
    return pd.DataFrame(d)
def met(tr,lo=0,hi=FULL):
    if tr is None or len(tr)==0 or 'entry_ts' not in tr.columns: return {'n':0}
    r=tr[(tr.entry_ts>=lo)&(tr.entry_ts<hi)]
    if len(r)==0: return {'n':0}
    s=stats(r); return {'n':s['n'],'net':s['net_r'],'avg':s['avg_r'],'win':s['win_rate'],'pf':s['pf'],'dd':s['max_dd_r']}
def add(rows,family,mode,sess_name,atr_min,side,stop,tgt,extra,tr):
    f=met(tr); e=met(tr,0,SPLIT); c=met(tr,SPLIT,FULL); v=met(tr,VAL,FULL)
    rows.append({'family':family,'mode':mode,'session':sess_name,'atr_min':atr_min,'side':side,'stop':stop,'tgt':tgt,'extra':extra,'n':f.get('n',0),'net':f.get('net',0),'avg':f.get('avg',0),'win':f.get('win',0),'pf':f.get('pf',0),'dd':f.get('dd',0),'early_n':e.get('n',0),'early_net':e.get('net',0),'cur_n':c.get('n',0),'cur_net':c.get('net',0),'val_n':v.get('n',0),'val_net':v.get('net',0)})
rows=[]
# F1 Trend pullback: 21/55 (8 optional), limit at micro EMA21, RSI, ATR, session, VP POC optional; no 200.
for mode in ('ma2','ma2_px55','ma3','ma3_px55','ma2_slope','ma3_slope'):
    bull,bear=trend(mode)
    for sn in ('all','weekday','london_ny','ny_overlap'):
        ss=sess(sn); base=ss&(df.f_macro_trending.fillna(False).astype(bool)) if False else ss
        for atr in (20,40,60):
            for rsi in (50,55):
                for micro in ('ema21','ema55','none'):
                    for vp in ('none','poc'):
                        bl=bull&base&(df.m_atr_percentile>=atr)&(df.m_rsi14<rsi)
                        bs=bear&base&(df.m_atr_percentile>=atr)&(df.m_rsi14>(100-rsi))
                        if micro=='ema21': bl&=df.m_close>df.m_ema21; bs&=df.m_close<df.m_ema21
                        if micro=='ema55': bl&=df.m_close>df.m_ema55; bs&=df.m_close<df.m_ema55
                        if vp=='poc': bl&=df.m_close>=df.m_poc; bs&=df.m_close<=df.m_poc
                        for stop,tgt in ((2.5,4),(3.5,6),(5.0,8)):
                            # limit pullback at EMA21; need price on correct side of EMA21 (approximate existing; if micro none still require)
                            bl2=bl&(df.m_close>df.m_ema21); bs2=bs&(df.m_close<df.m_ema21)
                            tr=simulate(df,pd.concat([mk(bl2,'long',stop,tgt,limit='ema21'),mk(bs2,'short',stop,tgt,limit='ema21')],ignore_index=True),timeout=10**9)
                            add(rows,'PB',mode,sn,atr,'both',stop,tgt,f'rsi{rsi}/{micro}/{vp}',tr)
# F2 Trend breakout: close > prior N high / low; no 200
for mode in ('ma2','ma2_px55','ma3','ma3_px55'):
    bull,bear=trend(mode)
    for sn in ('all','weekday','london_ny','ny_overlap'):
        ss=sess(sn)
        for n in (20,40,96):
            hi=df.m_high.rolling(n).max().shift(1); lo=df.m_low.rolling(n).min().shift(1)
            for atr in (20,40,60):
                for vr in (0,1.2):
                    bl=bull&ss&(df.m_close>hi)&(df.m_atr_percentile>=atr); bs=bear&ss&(df.m_close<lo)&(df.m_atr_percentile>=atr)
                    if vr: bl&=df.m_vol_ratio>=vr; bs&=df.m_vol_ratio>=vr
                    for stop,tgt in ((3,4),(4,6),(5,8)):
                        tr=simulate(df,pd.concat([mk(bl,'long',stop,tgt),mk(bs,'short',stop,tgt)],ignore_index=True),timeout=10**9)
                        add(rows,'BRK',mode,sn,atr,'both',stop,tgt,f'n{n}/vr{vr}',tr)
# F3 Mean reversion / prior-day VAH/VAL sweep, 21/55 optional trend backdrop
for mode in ('none','ma2','ma2_px55','ma3','ma3_px55'):
    if mode=='none': bull=bear=pd.Series(True,index=df.index)
    else: bull,bear=trend(mode)
    for sn in ('all','weekday','london_ny','ny_overlap'):
        ss=sess(sn)
        for atr in (20,40,60):
            for stop,tgt in ((2.5,2),(3.5,3),(5,4)):
                # long VAL reclaim with bullish backdrop OR neutral? test both aligned and no trend
                for use_trend in (True,False):
                    if mode=='none' and use_trend: continue
                    if use_trend: bl=bull&ss&(df.m_atr_percentile>=atr); bs=bear&ss&(df.m_atr_percentile>=atr)
                    else: bl=ss&(df.m_atr_percentile>=atr); bs=ss&(df.m_atr_percentile>=atr)
                    # prior-day low sweep reclaim (long) / high sweep reject (short)
                    lvlm=bl&(df.m_low<=df.pd_val)&(df.m_close>df.pd_val)
                    svlm=bs&(df.m_high>=df.pd_vah)&(df.m_close<df.pd_vah)
                    tr=simulate(df,pd.concat([mk(lvlm,'long',stop,tgt),mk(svlm,'short',stop,tgt)],ignore_index=True),timeout=10**9)
                    add(rows,'PDVA',mode,sn,atr,'both',stop,tgt,f'trend{use_trend}',tr)
x=pd.DataFrame(rows); x.to_csv('research/step12_xaut_reset/scan_results.csv',index=False)
print('configs',len(x))
for fam in ('PB','BRK','PDVA'):
 y=x[x.family==fam].sort_values('net',ascending=False).head(20); print('\n===',fam,'top==='); print(y.to_string(index=False))

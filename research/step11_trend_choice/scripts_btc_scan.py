import sys; sys.path.insert(0,'research/step5')
from lab import load, simulate, stats
import pandas as pd, numpy as np
pd.set_option('display.width',320)
df=load()
TRAIN=pd.Timestamp('2024-12-26',tz='UTC').value//10**6; SPLIT=pd.Timestamp('2026-09-01',tz='UTC').value//10**6; VAL=int(pd.Timestamp('2026-11-01',tz='UTC').value//10**6); FULL=10**18
def reg(mode):
    e8,e21,e55,e200=df.h_ema8,df.h_ema21,df.h_ema55,df.h_ema200; c=df.h_close
    s8,s21,s55=df.h_ema8_slope,df.h_ema21_slope,df.h_ema55_slope
    if mode=='old': return df.h_align=='bullish_stack', df.h_align=='bearish_stack'
    if mode=='ma3': return (e8>e21)&(e21>e55), (e8<e21)&(e21<e55)
    if mode=='ma3_slope': return (e8>e21)&(e21>e55)&(s8>0)&(s21>0)&(s55>0), (e8<e21)&(e21<e55)&(s8<0)&(s21<0)&(s55<0)
    if mode=='ma2': return e21>e55, e21<e55
    if mode=='ma2_slope': return (e21>e55)&(s21>0)&(s55>0), (e21<e55)&(s21<0)&(s55<0)
    if mode=='ma3_200': return (e8>e21)&(e21>e55)&(c>e200), (e8<e21)&(e21<e55)&(c<e200)
    if mode=='ma2_200': return (e21>e55)&(c>e200), (e21<e55)&(c<e200)
    raise ValueError(mode)
def sig(trend,micro,use_tr,use_vp,stop=2.5,tgt=6.0):
    bull,bear=reg(trend)
    if use_tr: bull=bull&df.f_macro_trending.fillna(False).astype(bool); bear=bear&df.f_macro_trending.fillna(False).astype(bool)
    c=df.m_close; e21=df.m_ema21; e55=df.m_ema55; e200=df.m_ema200; rsi=df.m_rsi14
    if micro=='old': ml=(c>e200)&(c>e55); ms=(c<e200)&(c<e55)
    elif micro=='no200': ml=(c>e55); ms=(c<e55)
    elif micro=='ema21': ml=(c>e21)&(c>e55); ms=(c<e21)&(c<e55)
    else: raise ValueError(micro)
    if use_vp=='none': vl=pd.Series(True,index=df.index); vs=vl
    elif use_vp=='poc': vl=c>=df.m_poc; vs=c<=df.m_poc
    elif use_vp=='val': vl=c>=df.m_val; vs=c<=df.m_vah
    elif use_vp=='inva': vl=df.m_price_loc=='in_va'; vs=vl
    else: raise ValueError(use_vp)
    L=bull&ml&(rsi<50)&(c>e21)&vl
    S=bear&ms&(rsi>50)&(c<e21)&vs
    x=df[L|S].copy(); x['side']=np.where(L[L|S],'long','short')
    e=x.m_ema21.to_numpy(); rd=x.m_atr.to_numpy()*stop
    x['sl']=np.where(x.side=='long',e-rd,e+rd); x['tp']=np.where(x.side=='long',e+tgt*rd,e-tgt*rd); x['limit']=e; x['pending_timeout_min']=120
    return x[['ts','side','sl','tp','limit','pending_timeout_min']]
def met(tr,lo=0,hi=FULL):
    r=tr[(tr.entry_ts>=lo)&(tr.entry_ts<hi)]
    if len(r)==0: return {'n':0}
    s=stats(r); return {'n':s['n'],'net':s['net_r'],'avg':s['avg_r'],'win':s['win_rate'],'pf':s['pf'],'dd':s['max_dd_r']}
rows=[]
for trend in ('old','ma3','ma3_slope','ma2','ma2_slope','ma3_200','ma2_200'):
 for micro in ('old','no200','ema21'):
  for ut in (True,False):
   for vp in ('none','poc','val'):
    ss=sig(trend,micro,ut,vp)
    if len(ss)==0: continue
    tr=simulate(df,ss,timeout=10**9); f=met(tr); e=met(tr,0,SPLIT); c=met(tr,SPLIT,FULL); v=met(tr,VAL,FULL)
    rows.append({'trend':trend,'micro':micro,'trending':ut,'vp':vp,'signals':len(ss),'n':f.get('n',0),'net':f.get('net',0),'avg':f.get('avg',0),'win':f.get('win',0),'pf':f.get('pf',0),'dd':f.get('dd',0),'early_n':e.get('n',0),'early_net':e.get('net',0),'cur_n':c.get('n',0),'cur_net':c.get('net',0),'val_n':v.get('n',0),'val_net':v.get('net',0)})
x=pd.DataFrame(rows); x.to_csv('research/step11_trend_choice/btc_scan_results.csv',index=False)
print('rows',len(x))
# top by net for no-VP and all
for vp in ('none','poc','val'):
 print('\n===',vp,'top net ==='); print(x[x.vp==vp].sort_values('net',ascending=False).head(20).to_string(index=False))
print('\n=== baseline old/micro old/trending true/none ==='); print(x[(x.trend=='old')&(x.micro=='old')&(x.trending==True)&(x.vp=='none')].to_string(index=False))

import sys; sys.path.insert(0,'research/step5')
from lab import *
import pandas as pd, numpy as np
pd.set_option('display.width',260); pd.set_option('display.max_rows',120)
df=load()
# rolling extrema (ex ante, shifted)
for n in (20,40,60):
    df[f'hh{n}']=df['m_high'].rolling(n).max().shift(1); df[f'll{n}']=df['m_low'].rolling(n).min().shift(1)
df['reclaim_up']=df['m_close']>df['m_open']; df['reclaim_dn']=df['m_close']<df['m_open']
df['above_e8']=df['m_close']>df['m_ema8']; df['below_e8']=df['m_close']<df['m_ema8']
df['above_e21']=df['m_close']>df['m_ema21']; df['below_e21']=df['m_close']<df['m_ema21']
df['macro_up']=df['f_macro_trend_up'].fillna(False).astype(bool); df['macro_dn']=df['f_macro_trend_down'].fillna(False).astype(bool); df['macro_rng']=df['f_macro_trend_range'].fillna(False).astype(bool)
df['align_up']=df['xt_trend_align']=='aligned_up'; df['align_dn']=df['xt_trend_align']=='aligned_down'
EARLY=0; SPLIT=pd.Timestamp('2025-12-24',tz='UTC').value//10**6; FULL=10**18

def signal_from(mask, side, stop_atr, target_r, *, stop_ref='m_atr', tp_mode='rr'):
    x=df[mask].copy()
    if x.empty: return pd.DataFrame(columns=['ts','side','sl','tp','branch'])
    atr=x['m_atr'].to_numpy(); entry=x['e_open'].to_numpy()
    risk=stop_atr*atr + SLIP
    if side=='long': sl=entry-risk; tp=entry+target_r*risk
    else: sl=entry+risk; tp=entry-target_r*risk
    return pd.DataFrame({'ts':x.ts.astype('int64'),'side':side,'sl':sl,'tp':tp})

def show(name, maskL, maskS, stop_atr, target_r, top=1):
    trs=[]
    for side,mask in (('long',maskL),('short',maskS)):
        if mask is None: continue
        sig=signal_from(mask,side,stop_atr,target_r)
        if not sig.empty: trs.append(simulate(df,sig))
    tr=pd.concat(trs,ignore_index=True) if trs else pd.DataFrame()
    if len(tr)==0: return None
    return {'name':name,'full':stats(tr),'early':stats(tr,0,SPLIT),'cur':stats(tr,SPLIT,FULL),'tr':tr}

rows=[]
# T1: macro trend pullback; variants
for trend_name, up, dn in [('macro',df.macro_up,df.macro_dn),('align',df.align_up,df.align_dn)]:
 for rsi_thr in (40,45,50):
  for reclaim in ('none','reclaim','e8'):
   condL=up & (df.m_rsi14<rsi_thr) & df.below_e21
   condS=dn & (df.m_rsi14>100-rsi_thr) & df.above_e21
   if reclaim=='reclaim': condL &= df.reclaim_up; condS &= df.reclaim_dn
   if reclaim=='e8': condL &= df.above_e8; condS &= df.below_e8
   for stop_atr in (1.5,2.0,2.5):
    for target_r in (2,3,4):
     r=show(f'T1 {trend_name} rsi<{rsi_thr} {reclaim} s{stop_atr} t{target_r}',condL,condS,stop_atr,target_r)
     if r and r['full']['n']>=15: rows.append(r)
# T2: breakout
for trend_name, up, dn in [('macro',df.macro_up,df.macro_dn),('align',df.align_up,df.align_dn)]:
 for n in (20,40,60):
  for volmin in (1.0,1.2):
   condL=up & (df.m_close>df[f'hh{n}']) & (df.m_vol_ratio>volmin)
   condS=dn & (df.m_close<df[f'll{n}']) & (df.m_vol_ratio>volmin)
   for stop_atr in (1.5,2.0,2.5):
    for target_r in (2,3,4):
     r=show(f'T2 {trend_name} br{n} vol>{volmin} s{stop_atr} t{target_r}',condL,condS,stop_atr,target_r)
     if r and r['full']['n']>=15: rows.append(r)
# T3: alignment + close side / pullback not needed
for stop_atr in (1.5,2.0,2.5):
 for target_r in (2,3,4):
  for mode,cl,cs in [('align',df.align_up,df.align_dn),('macro',df.macro_up,df.macro_dn)]:
   condL=cl & df.above_e8; condS=cs & df.below_e8
   r=show(f'T3 {mode} above/below e8 s{stop_atr} t{target_r}',condL,condS,stop_atr,target_r)
   if r and r['full']['n']>=15: rows.append(r)
# M1: range VAH short / below VAL?; RSI long/short
for range_name, rng in [('range',df.macro_rng),('lowadx',df.h_adx<20),('rangeORlow',df.macro_rng | (df.h_adx<20))]:
 for stop_atr in (1.2,1.5,2.0):
  for target_r in (0.8,1.0,1.5,2.0):
   condS=rng & (df.m_price_loc=='above_vah')
   condL=rng & (df.m_rsi14<35)
   r=show(f'M1 {range_name} VAHshort/RSI35long s{stop_atr} t{target_r}',condL,condS,stop_atr,target_r)
   if r and r['full']['n']>=15: rows.append(r)
for range_name, rng in [('range',df.macro_rng),('lowadx',df.h_adx<20),('rangeORlow',df.macro_rng | (df.h_adx<20))]:
 for rsi_thr in (30,35,40):
  for stop_atr in (1.2,1.5,2.0):
   for target_r in (0.8,1.0,1.5,2.0):
    for mode,condL,condS in [('long_only',rng&(df.m_rsi14<rsi_thr),None),('short_only',None,rng&(df.m_rsi14>100-rsi_thr))]:
     r=show(f'M2 {range_name} {mode} rsi{rsi_thr} s{stop_atr} t{target_r}',condL,condS,stop_atr,target_r)
     if r and r['full']['n']>=15: rows.append(r)

print('evaluated',len(rows))
rows_sorted=sorted(rows,key=lambda r:r['full']['net_r'],reverse=True)
print('\n=== TOP by full net ===')
for r in rows_sorted[:25]:
 print(f"{r['name']:55s} full[{fmt(r['full'])}] early[{fmt(r['early'])}] cur[{fmt(r['cur'])}]")
print('\n=== TOP by avg (n>=30) ===')
for r in sorted([x for x in rows if x['full']['n']>=30],key=lambda r:r['full']['avg_r'],reverse=True)[:20]:
 print(f"{r['name']:55s} full[{fmt(r['full'])}] early[{fmt(r['early'])}] cur[{fmt(r['cur'])}]")
# save a compact list
pd.DataFrame([{'name':r['name'],**{k:r['full'].get(k) for k in ('n','net_r','avg_r','win_rate','pf','max_dd_r')},'early_n':r['early'].get('n'),'early_net':r['early'].get('net_r'),'cur_n':r['cur'].get('n'),'cur_net':r['cur'].get('net_r')} for r in rows]).to_csv('research/step5/data/explore1_results.csv',index=False)

import sys; sys.path.insert(0,'research/step6')
from lab import *
import pandas as pd, numpy as np
pd.set_option('display.width',280)
df=load(); SPLIT=pd.Timestamp('2026-09-01',tz='UTC').value//10**6; VAL=int(pd.Timestamp("2026-11-01",tz="UTC").value//10**6); FULL=10**18
df['rng']=df.f_macro_trend_range.fillna(False).astype(bool); df['mix']=df.h_align=='mixed'; df['up']=df.f_macro_trend_up.fillna(False).astype(bool); df['dn']=df.f_macro_trend_down.fillna(False).astype(bool); df['bull']=df.h_align=='bullish_stack'; df['bear']=df.h_align=='bearish_stack'
df['bb_mid']=df.m_close.rolling(20).mean(); df['bb_std']=df.m_close.rolling(20).std(); df['bb_up']=df.bb_mid+2*df.bb_std; df['bb_lo']=df.bb_mid-2*df.bb_std
def sig(mask,side,stop,tgt):
 x=df[mask]; e=x.e_open.to_numpy(); rd=stop*x.m_atr.to_numpy(); sl=e-rd if side=='long' else e+rd; tp=e+tgt*rd if side=='long' else e-tgt*rd
 return pd.DataFrame({'ts':x.ts.to_numpy(),'side':side,'sl':sl,'tp':tp})
def ev(tag,L,S,stop,tgt):
 tr=pd.concat([simulate(df,sig(L,'long',stop,tgt)),simulate(df,sig(S,'short',stop,tgt))],ignore_index=True)
 if len(tr)<15: return None
 f=stats(tr); e=stats(tr,0,SPLIT); c=stats(tr,SPLIT,FULL); v=stats(tr,VAL,FULL)
 return {'name':tag,'n':f['n'],'net':f['net_r'],'avg':f['avg_r'],'win':f['win_rate'],'pf':f['pf'],'dd':f['max_dd_r'],'early_net':e.get('net_r'),'cur_net':c.get('net_r'),'val_n':v.get('n',0),'val_net':v.get('net_r'),'long_n':f.get('long',{}).get('n',0),'long_net':f.get('long',{}).get('net_r'),'short_n':f.get('short',{}).get('n',0),'short_net':f.get('short',{}).get('net_r')}
rows=[]
# base regimes and signal families
base_sets={
 'all': (pd.Series(True,index=df.index),pd.Series(True,index=df.index)),
 'rngmix': (df.rng|df.mix, df.rng|df.mix),
 'up': (df.up, df.dn),   # buy dips in up; sell rallies in down
 'bull': (df.bull, df.bear),
}
long_sigs={
 'rsi7<25': df.m_rsi7<25, 'rsi14<30': df.m_rsi14<30, 'below_val': df.m_price_loc=='below_val', 'bb_lo': df.m_close<df.bb_lo,
 'rsi7<25+cvdbull': (df.m_rsi7<25)&(df.m_cvd_state=='bull'), 'rsi14<30+cvdbull': (df.m_rsi14<30)&(df.m_cvd_state=='bull'),
 'rsi7<25+taker': (df.m_rsi7<25)&(df.m_taker_buy>0.55), 'rsi14<30+taker': (df.m_rsi14<30)&(df.m_taker_buy>0.55),
 'rsi7<25+wck': (df.m_rsi7<25)&(df.m_lower_wick>0.3), 'rsi7<25+vol': (df.m_rsi7<25)&(df.m_vol_ratio>1.2),
}
short_sigs={
 'rsi7>75': df.m_rsi7>75, 'rsi14>70': df.m_rsi14>70, 'above_vah': df.m_price_loc=='above_vah', 'bb_up': df.m_close>df.bb_up,
 'rsi7>75+cvdbear': (df.m_rsi7>75)&(df.m_cvd_state=='bear'), 'rsi14>70+cvdbear': (df.m_rsi14>70)&(df.m_cvd_state=='bear'),
 'rsi7>75+taker': (df.m_rsi7>75)&(df.m_taker_buy<0.45), 'rsi14>70+taker': (df.m_rsi14>70)&(df.m_taker_buy<0.45),
 'rsi7>75+wck': (df.m_rsi7>75)&(df.m_upper_wick>0.3), 'rsi7>75+vol': (df.m_rsi7>75)&(df.m_vol_ratio>1.2),
}
for bname,(bL,bS) in base_sets.items():
 for lname,Lc in long_sigs.items():
  for sname,Sc in short_sigs.items():
   L=bL&Lc; S=bS&Sc
   for stop in (2.0,3.0,4.0):
    for tgt in (0.5,0.8,1.0,1.5):
     r=ev(f'MR12 {bname} L:{lname} S:{sname} s{stop} t{tgt}',L,S,stop,tgt)
     if r: rows.append(r)
x=pd.DataFrame(rows); x.to_csv('research/step6/data/explore12_results.csv',index=False)
print('evaluated',len(x),'positive',(x.net>0).sum())
print(x[(x.n>=20)].sort_values('net',ascending=False).head(25).to_string(index=False))
print('\ntop win n>=20'); print(x[x.n>=20].sort_values('win',ascending=False).head(15).to_string(index=False))

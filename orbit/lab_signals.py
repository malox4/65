"""Spot M15 features. Use only completed bars, no same-bar fills."""
import numpy as np
import pandas as pd
from concurrent.futures import ProcessPoolExecutor
from .universe100 import ROOT,DIR,load,agg,channels,roll,ema,lag,signed,stamp,Market,detect,confluence
from .universe_futures import STORE
from bot.research.indicators import rsi
coins=pd.read_csv(ROOT/'universe100.csv')
T=np.arange(stamp(8),stamp(12),900)
E=T+900
day=(E+18000)//86400
minute=(E//60+300)%1440
EVENTS={'Jobs':['08-07','09-04','10-02','11-06'],'CPI':['08-12','09-11','10-14','11-10'],
        'PPI':['08-13','09-10','10-15','11-13'],'FOMC':['09-16','10-28']}
calendar=sorted((int(pd.Timestamp('2026-'+d+(' 14:00' if k=='FOMC' else ' 08:30'),tz='America/New_York').timestamp()),k) for k,days in EVENTS.items() for d in days)
def past(s,n=3):
    x=s.copy()
    for i in range(1,n):x=np.where(x,x,np.r_[np.zeros(i,dtype=np.int8),s[:-i]])
    return x
def votes(values,n=3):
    x=np.array([past(v,n) for v in values])
    return (x==1).sum(0),(x==-1).sum(0)
def extra(a,tick,s,btc,delta):
    rules,_,A=channels(a,tick,s)
    market=Market(s+'USDT',agg(a,1),agg(a,4),agg(a,16),agg(btc,1),agg(btc,4))
    t,o,h,l,c,v,q=a.T
    for k in ['double','head_shoulders','flag','btc_divergence']:rules[k]=np.zeros(len(c),np.int8)
    for event in detect(market):
        if event['pattern'] in ('double','head_shoulders','flag','btc_divergence'):
            rules[event['pattern']][event['i']]=event['side']
    for k in list(rules):
        if k.startswith('orbit_'):del rules[k]
    b=btc[:,4]
    br=pd.Series(b/lag(b)-1); cr=pd.Series(c/lag(c)-1)
    beta=(cr.rolling(192).cov(br)/br.rolling(192).var()).values
    corr=cr.rolling(192).corr(br).values
    residual=cr.values-beta*br.values
    sigma=lag(roll(residual,96,'std'))
    shock=br.values/lag(roll(br.values,96,'std'))
    trend=np.sign(ema(c,20)-ema(c,50))
    fast=ema(c,9);slow=ema(c,21)
    avg=lag(roll(q,20))
    hi=lag(roll(h,20,'max'));lo=lag(roll(l,20,'min'))
    up=c>hi;down=c<lo
    width=np.maximum(h-l,tick)
    r=rsi(c,14)
    mid=roll(c,20); sd=roll(c,20,'std')
    z=(c-mid)/np.maximum(sd,tick)
    base=rules.copy()
    rules['old_OB']=confluence(base['ob_inside'],base['order_block'])
    rules['old_CHoCH']=confluence(base['choch'],base['trend_pullback'])
    rules['beta_lag']=signed((corr>.5)&(shock>1.5)&(residual<-.5*sigma),(corr>.5)&(shock< -1.5)&(residual>.5*sigma))
    rules['residual_revert']=signed((corr>.4)&(residual< -2*sigma)&(delta>-.2),(corr>.4)&(residual>2*sigma)&(delta<.2))
    rules['flow_break']=signed(up&(delta>.2)&(q>avg),down&(delta<-.2)&(q>avg))
    rules['absorption']=signed((delta<-.25)&(c>o)&(q>1.5*avg),(delta>.25)&(c<o)&(q>1.5*avg))
    rules['failed_break']=signed((l<lo)&(c>lo)&(c>o),(h>hi)&(c<hi)&(c<o))
    rules['engulf']=signed((o<=lag(c))&(c>lag(o))&(lag(o)>lag(c)),(o>=lag(c))&(c<lag(o))&(lag(o)<lag(c)))
    rules['pinbar']=signed((np.minimum(o,c)-l>.66*width)&(l<lo),(h-np.maximum(o,c)>.66*width)&(h>hi))
    rules['ema_cross']=signed((fast>slow)&(lag(fast)<=lag(slow)),(fast<slow)&(lag(fast)>=lag(slow)))
    rules['bb_return']=signed((lag(z)<-2)&(z>=-2),(lag(z)>2)&(z<=2))
    rules['rsi_exit']=signed((r>=30)&(lag(r)<30),(r<=70)&(lag(r)>70))
    rules['donchian']=signed(up,down)
    triangle=(hi<lag(hi,10))&(lo>lag(lo,10))
    rules['triangle']=signed(triangle&up,triangle&down)
    rules['ascending_descending']=signed((abs(hi-lag(hi,10))<.2*A)&(lo>lag(lo,10))&up,
                                          (abs(lo-lag(lo,10))<.2*A)&(hi<lag(hi,10))&down)
    rules['momentum_1h']=signed((c/lag(c,4)-1>2*A/c)&(c>o),(c/lag(c,4)-1< -2*A/c)&(c<o))
    rules['reversal_1h']=-rules['momentum_1h']
    rules['trend_flow']=signed((trend>0)&(l<fast)&(c>fast)&(delta>.15),(trend<0)&(h>fast)&(c<fast)&(delta<-.15))
    rules['trap_flow']=confluence(rules['failed_break'],rules['absorption'])
    rules['sweep_tape']=confluence(rules['failed_break'],rules['tape'])
    rules['structure_flow']=confluence(rules['choch'],rules['flow_break'])
    rules['VWAP_tape']=confluence(rules['vwap_reclaim'],rules['tape'])
    rules['break_retest']=confluence(rules['donchian'],rules['bos_retest'])
    rules['ob_flow']=confluence(rules['order_block'],rules['trend_flow'])
    rules['sweep_rsi']=confluence(rules['failed_break'],rules['rsi_exit'])
    names='ob_inside liq_ob ultra DR tape matic brake buy_sell_v1 sessions_margin order_block'.split()
    for name,values in [('ten',[base[k] for k in names]),('repo',list(base.values()))]:
        for n in [1,3]:
            pos,neg=votes(values,n)
            for threshold in ([2,3,4,5,7,10] if name=='ten' else [3,5,7,10]):
                rules[f'{name}_{threshold}_bars{n}']=signed((pos>=threshold)&(pos>neg),(neg>=threshold)&(neg>pos))
    # Require independent families to agree, with abstention on a tie.
    families=[]
    for keys in ['choch order_block bos_retest range_retest','head_shoulders double flag triangle',
                 'DR tape matic brake','ultra trend_pullback ema_cross momentum_1h',
                 'absorption flow_break trend_flow','rsi_exit bb_return failed_break','beta_lag btc_divergence']:
        pos,neg=votes([rules[k] for k in keys.split()])
        families.append(signed(pos>neg,neg>pos))
    pos,neg=votes(families,1)
    for k in (2,3,4,5):
        rules[f'families_{k}']=signed((pos>=k)&(neg==0),(neg>=k)&(pos==0))
    return rules,A/c
def prepare(rec):
    s,tick=rec
    a=load(s); btc=load('BTC')
    q=a[:,6];c=a[:,4]
    buy=np.concatenate([pd.read_csv(DIR/f'{s}USDT-15m-2026-{m:02}.zip',header=None,usecols=[10]).values[:,0] for m in range(8,12)])
    delta=2*buy/np.maximum(q,1e-10)-1
    rules,atr=extra(a,tick,s,btc,delta)
    np.savez(DIR/f'lab_{s}.npz',**rules,atr=atr,q=q,c=c,h=a[:,2],l=a[:,3],delta=delta)
if __name__=='__main__':
    with ProcessPoolExecutor(6) as pool:list(pool.map(prepare,zip(coins.symbol,coins.tick)))

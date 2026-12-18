"""Intraday replay using local UTC+5 days. No broker access."""
from concurrent.futures import ProcessPoolExecutor
from datetime import date,timedelta
import numpy as np
import pandas as pd
from .universe100 import load, december, channels, ROOT, DIR, confluence, PROFILES, stamp

OFFSET=18000
DURATIONS=(1,2,4,8)
NAMES=list(pd.read_csv(ROOT/'universe_leaders.csv').strategy)+[
    'buy_sell_v1 + trend_pullback / London / base',
    'liq_ob + sessions_margin / London / base']


def candidates(record):
    symbol,tick=record
    bars=np.concatenate([load(symbol),december(symbol)])
    t,o,h,l,c,v,q=bars.T
    signals,h4,atr=channels(bars,tick,symbol)
    hour=(t//3600)%24
    turnover=pd.Series(q).rolling(96).sum().values
    out=[]
    for k,name in enumerate(NAMES):
        pair,gate,profile=name.split(' / ')
        a,b=pair.split(' + ')
        x=confluence(signals[a],signals[b])
        keep={'H4':h4==x,'London':(hour>=7)&(hour<16),'NY':(hour>=13)&(hour<22),
              'Tokyo':hour<9,'all':np.ones(len(t),bool)}[gate]
        for i in np.flatnonzero((x!=0)&keep):
            entry=int(t[i])+900
            minute=((entry+OFFSET)%86400)//60
            if not stamp(8,12)-OFFSET<=entry<stamp(12,18)-OFFSET or minute>=1425:
                continue
            out.append((k,entry,-turnover[i],symbol,int(x[i]),atr[i]/o[i+1]))
    return out


def fill(row,hours,market):
    k,entry,_,symbol,d,rel=row
    start,prices,ft,rates=market[symbol]
    i=(entry-start)//900
    mult,tp,_=PROFILES[NAMES[k].split(' / ')[2]]
    opening=prices[i,0]
    risk=max(.005,rel*mult)*opening
    limit=min(hours*4,95-((entry+OFFSET)%86400)//900)
    reason='time' if limit==hours*4 else 'day'
    for j in range(i,i+limit):
        o,h,l,c=prices[j]
        if ((l if d==1 else h)-opening)*d<=-risk:
            gross=min(-1,d*(o-opening)/risk)
            reason='stop'
            break
        if ((h if d==1 else l)-opening)*d>=tp*risk:
            gross=tp
            reason='target'
            break
        gross=d*(c-opening)/risk
    exit_time=start+(j+1)*900
    carry=0 if ft is None else -d*opening/risk*rates[(ft>entry)&(ft<=exit_time-900)].sum()
    cost=.001*opening/risk
    return (entry,exit_time,symbol,d,reason,gross+carry-cost,gross+carry-2*cost)


def simulate(rows,hours,market):
    active={}
    ledger=[]
    for r in rows:
        _,entry,_,s,_,_=r
        if s not in market: continue
        active={coin:end for coin,end in active.items() if end>entry}
        if s in active or len(active)>=5:continue
        trade=fill(r,hours,market)
        active[s]=trade[1]
        ledger.append(trade)
    df=pd.DataFrame(ledger,columns=['entry','exit','symbol','side','reason','R','stress'])
    for col in ('entry','exit'):
        df[col]=pd.to_datetime(df[col]+OFFSET,unit='s')
    assert (df.entry.dt.date==df.exit.dt.date).all()
    assert ((df.exit-df.entry).dt.total_seconds()<=hours*3600).all()
    return df


def metrics(df,begin,end):
    part=df[(df.entry>=begin)&(df.entry<end)]
    daily=part.groupby(part.exit.dt.normalize()).R.sum().reindex(
        pd.date_range(begin,end,inclusive='left'),fill_value=0)
    eq=np.r_[0,part.groupby('exit').R.sum().cumsum()]
    dd=max(np.maximum.accumulate(eq)-eq)
    return dict(n=len(part),win=int((part.R>0).sum()),positive=int((daily>0).sum()),
        negative=int((daily<0).sum()),empty=len(daily)-part.exit.dt.date.nunique(),
        net=part.R.sum(),stress=part.stress.sum(),mean=daily.mean(),worst=daily.min(),
        best=daily.max(),median=daily.median(),dd=dd,
        score=daily.mean()/(1+dd))


def main():
    coins=pd.read_csv(ROOT/'universe100.csv')
    market={}
    for s in coins.symbol:
        bars=np.concatenate([load(s),december(s)])
        market[s]=(int(bars[0,0]),bars[:,1:5],None,None)
    with ProcessPoolExecutor(6) as pool:
        rows=sorted(r for batch in pool.map(candidates,zip(coins.symbol,coins.tick)) for r in batch)
    pd.DataFrame(rows).to_csv(DIR/'intraday.csv',index=False)
    print('signals',len(rows),flush=True)
    trials=[]
    for k,name in enumerate(NAMES):
        subset=[r for r in rows if r[0]==k and r[1]<stamp(11)-OFFSET]
        for hours in DURATIONS:
            df=simulate(subset,hours,market)
            tr=metrics(df,'2026-08-12','2026-10-01')
            val=metrics(df,'2026-10-01','2026-11-01')
            eligible=tr['n']>=100 and val['n']>=60
            score=min(tr['score'],val['score']) if eligible else -np.inf
            trials.append((score,k,hours,tr['net'],val['net'],tr['positive'],val['positive']))
    trials.sort(reverse=True)
    print('selected',trials[:5],flush=True)
    results=[]
    for score,k,hours,train,valid,_,_ in trials:
        df=simulate([r for r in rows if r[0]==k],hours,market)
        m=metrics(df,'2026-11-01','2026-12-18')
        results.append(dict(mix=NAMES[k],hours=hours,selection_score=score,train=train,october=valid,**m))
        if len(results)==1:
            print(NAMES[k],hours,m,flush=True)
            df.to_csv(ROOT/'intraday_trades.csv',index=False,float_format='%.7f')
            daily=df.groupby(df.entry.dt.normalize()).agg(trades=('R','size'),net_R=('R','sum'),stress_R=('stress','sum'))
            daily.reindex(pd.date_range('2026-08-12','2026-12-17'),fill_value=0).to_csv(ROOT/'intraday_days.csv',index_label='Tashkent',float_format='%.7f')
    pd.DataFrame(results).to_csv(ROOT/'intraday_results.csv',index=False,float_format='%.7f')


if __name__=='__main__':
    main()

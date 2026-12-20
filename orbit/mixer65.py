"""Chronological H1 paper mix comparison. No Telegram/news/Pandich event history is assumed."""
import argparse,json,itertools
from pathlib import Path
import numpy as np
import pandas as pd
from orbit.council65 import Position,features,record,trend,track
from orbit.time_machine65 import H,replay
from orbit.pullback65 import signals

FILTERS=('flow','trend2','ema','momentum','mc','strong_volume')
PERIODS={'check':('2026-06-01','2026-08-01'),'train':('2026-08-01','2026-10-01'),
         'val':('2026-10-01','2026-12-01'),'dec':('2026-12-01','2026-12-20')}
def raw(root,coin):
    p=Path(root); frames=[pd.read_csv(f,header=None,skiprows=1) for f in sorted(p.glob(coin+'USDT-1h-*.zip'))]
    f=p/(coin+'.json')
    if f.exists():frames.append(pd.DataFrame(json.loads(f.read_text())).iloc[:-1])
    if not frames:raise ValueError('No candles')
    a=pd.concat(frames).astype(float);a.index=pd.to_datetime(a[0],unit='ms',utc=True)
    return a[~a.index.duplicated()].sort_index().asfreq('h')
def generate(root):
    btc=raw(root,'BTC')[4];btc_ma=btc.rolling(48).mean()
    coins=sorted({p.stem for p in Path(root).glob('*.json')})
    rows=[]; coverage=[]
    for coin in coins:
        a=raw(root,coin);b=a[[1,2,3,4]].rename(columns={1:'open',2:'high',3:'low',4:'close'})
        o,h,l,c,v=[a[k] for k in (1,2,3,4,7)]
        atr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1,skipna=False).rolling(14).mean()
        hi=h.shift().rolling(24).max();lo=l.shift().rolling(24).min(); med=v.shift().rolling(24).median()
        vol=(v>=500000)&(v>=1.5*med); share=a[10]/v
        short=(h>hi)&(c<hi)&(c<o)&((h-c)>=.65*(h-l))&vol&(btc<=btc_ma).reindex(a.index)
        long=(l<lo)&(c>lo)&(c>o)&((c-l)>=.65*(h-l))&vol&(btc>=btc_ma).reindex(a.index)
        f=features(b);pb=signals(b);ema20=c.ewm(span=20,adjust=False,min_periods=20).mean();ema50=c.ewm(span=50,adjust=False,min_periods=50).mean()
        coverage.append(coin)
        for direction,trigger,edge,extreme in [(-1,short,hi,h),(1,long,lo,l)]:
            for i in np.flatnonzero(trigger.fillna(False)):
                j=i+1
                if j>=len(a):continue
                t=a.index[j]
                if t<a.index[i]+H or not np.isfinite(o.iloc[j]) or t>=pd.Timestamp('2026-12-20',tz='UTC'):continue
                group=next((g for g,(start,end) in PERIODS.items() if pd.Timestamp(start,tz='UTC')<=t<pd.Timestamp(end,tz='UTC')),None)
                if group is None:continue
                e=float(o.iloc[j]);s=float(extreme.iloc[i]-direction*.15*atr.iloc[i]);risk=direction*(e-s);tp=e+direction*2.5*risk
                if e<=0 or direction*(e-edge.iloc[i])<=0 or not .004<=risk/e<=.03 or tp<=0:continue
                try:
                    sim=replay(b,t,e,s,tp,n=2000)
                    p=Position.open(e,s,tp);row=f.loc[t]
                    aligned=sum(trend(record(row,k))==direction for k in ('1h','4h','24h'))
                    flags=dict(flow=bool(direction*(share.iloc[i]-.5)>=.05),trend2=aligned>=2,
                        ema=bool(direction*(ema20.iloc[i]-ema50.iloc[i])>0 and direction*(ema20.iloc[i]-ema20.iloc[i-3])>0),
                        momentum=bool(direction*(c.iloc[i]-c.iloc[i-3])>0),mc=sim['mean_net_pct']>0,
                        strong_volume=bool(v.iloc[i]>=2.5*med.iloc[i]))
                    z=track(b,f,t,p,'council');fixed=track(b,f,t,p,'fixed_open')
                    rows.append(dict(coin=coin,t=t,group=group,direction=direction,entry=e,stop=s,target=tp,
                        pullback=bool(pb.dir.iloc[i]==direction),**flags,status=z['status'],end=z['asof'],
                        net=z['net_pct'],fixed_net=fixed['net_pct'],fixed_status=fixed['status'],hours=z['hours']))
                except ValueError:continue
    return pd.DataFrame(rows),coverage

def metrics(rows,group):
    start,end=PERIODS[group]; cutoff=pd.Timestamp(end,tz='UTC')
    r=rows[rows.group==group].sort_values(['t','coin'])
    # One concurrent position per symbol, state known only after entry.
    busy={};keep=[]
    for x in r.itertuples():
        if x.coin in busy and x.t<busy[x.coin]:continue
        busy[x.coin]=pd.Timestamp(x.end) if x.status!='OPEN' else cutoff
        keep.append(x.Index)
    r=r.loc[keep]
    c=r[(r.status!='OPEN')&(pd.to_datetime(r.end,utc=True)<=cutoff)]
    n=len(c); pos=c.net[c.net>0].sum();neg=-c.net[c.net<0].sum()
    return dict(signals=len(r),closed=n,unclosed=len(r)-n,coins=c.coin.nunique(),win=100*(c.net>0).mean() if n else np.nan,
        mean=c.net.mean(),mean_double_cost=(c.net-.16).mean(),pf=pos/neg if neg>0 else np.nan)
def grid(r):
    out=[]
    for bits in itertools.product((0,1),repeat=len(FILTERS)):
        filters=[f for f,x in zip(FILTERS,bits) if x]
        q=r[r[filters].all(axis=1)] if filters else r
        for g in PERIODS:out.append(dict(mix='+'.join(filters) or 'TV_sweep_base',group=g,**metrics(q,g)))
    return pd.DataFrame(out)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--archive',default='perp');p.add_argument('--out',default='orbit/mixer65_grid.csv');p.add_argument('--trades',default='orbit/mixer65_trades.csv');a=p.parse_args()
    r,coins=generate(a.archive);r.to_csv(a.trades,index=False);g=grid(r);g.to_csv(a.out,index=False)
    print('Archive symbols:',len(coins),'candidates:',len(r),'candidate symbols:',r.coin.nunique())
    train=g[(g.group=='train')&(g.closed>=30)].sort_values(['mean_double_cost','closed'],ascending=False)
    print('TRAIN TOP');print(train.head(8).to_string(index=False))
    if len(train):print('SELECTED',g[g.mix==train.iloc[0]['mix']].to_string(index=False))
    print('BASE',g[g.mix=='TV_sweep_base'].to_string(index=False))

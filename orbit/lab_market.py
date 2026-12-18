"""Event study, market regime, spot filters and futures inputs."""
from .lab_signals import *
from pathlib import Path
PAIRS=pd.read_csv(ROOT/'lab_pairs.csv').set_index('symbol').pair
def read_future(s):
    p=PAIRS[s]
    if pd.isna(p):return None
    def read(k):
        files=[STORE/f'{p}-{k}-2026-{m:02}.zip' for m in range(8,12)]
        if not all(f.exists() for f in files):raise FileNotFoundError(s)
        return pd.concat([pd.read_csv(f) for f in files],ignore_index=True)
    a=read('1m')
    f=read('fundingRate')
    times=a.open_time.values//1000
    assert np.array_equal(times,np.arange(stamp(8),stamp(12),60)),s
    o,h,l,c,q=bars=a[['open','high','low','close','quote_volume']].values.T.copy()
    assert np.isfinite(bars).all() and ((l>0)&(l<=np.minimum(o,c))&(h>=np.maximum(o,c))&(q>=0)).all(),s
    ft=f.calc_time.values//60000-T[0]//60
    rate=f.last_funding_rate.values
    assert np.isfinite(rate).all() and np.diff(np.r_[0,ft,len(o)]).max()<=481 and np.diff(ft).min()>0,s
    np.savez(DIR/f'perp_{s}.npz',bars=bars,ft=ft,rate=rate)
    return s
def daily(x,n,op='mean'):
    return getattr(pd.DataFrame(x.T).rolling(n),op)().values.T
def prev(x,k):
    a=np.roll(x,k,axis=1);a[:,:k]=np.nan
    return a
def read_signals():
    z={}
    for s in coins.symbol:
        with np.load(DIR/f'lab_{s}.npz') as f:
            for k in f.files:z.setdefault(k,[]).append(f[k])
    signals={k:np.array(v) for k,v in z.items()}
    c,h,l,atr,q,delta=[signals.pop(k) for k in ('c','h','l','atr','q','delta')]
    r=c/prev(c,1)-1
    hour=c/prev(c,4)-1
    dailyret=c/prev(c,96)-1
    volume=daily(q,96,'sum')
    eligible=(volume>=3e6)&(daily(q,4,'min')>=10000)
    safe=(abs(r)<.015)&(abs(hour)<.03)&(abs(dailyret)<.10)&(h/l<1.025)&(daily(h,4,'max')/daily(l,4,'min')<1.04)&(q<=5*prev(daily(q,20),1))
    breadth=np.mean(hour>0,axis=0)
    regime=np.where((breadth>=.7)&(hour[0]>0),1,np.where((breadth<=.3)&(hour[0]<0),-1,0))
    rank=pd.DataFrame(hour).rank(axis=0,pct=True).values
    signals['leaders']=signed((rank>.90)&(regime==1),(rank<=.1)&(regime==-1))
    signals['laggards']=signed((rank<.3)&(regime==1)&(delta>0),(rank>.7)&(regime==-1)&(delta<0))
    signals['range_fade']=signed((rank<=.1)&(regime==0)&(r>0),(rank>.9)&(regime==0)&(r<0))
    for name in ['old_OB','head_shoulders','double','flag','families_2','repo_3_bars3','ten_3_bars3','flow_break','absorption','residual_revert','sweep_rsi','failed_break','trend_flow','bb_return','beta_lag','triangle','tape','VWAP_tape','momentum_1h']:
        x=signals[name]
        signals[name+'_aligned']=x*(x==regime)
        signals[name+'_flat']=x*(regime==0)
        signals[name+'_counter']=x*(x==-regime)
    return signals,c,h,l,atr,volume,eligible,safe,regime
def event_study(c):
    results=[]
    for t,name in calendar:
        i=np.searchsorted(E,t)
        same=np.flatnonzero((E%86400==t%86400)&(E//86400%7==t//86400%7)&(abs(E-t)<=42*86400))
        same=np.array([j for j in same if all(abs(E[j]-x)>7200 for x,_ in calendar)])
        for n in [1,4]:
            ret=100*(c[:,i+n]/c[:,i]-1)
            control=100*(c[:,same+n]/c[:,same]-1)
            results.append(dict(utc=str(pd.Timestamp(t,unit='s')),event=name,minutes=15*n,controls=len(same),
                btc=ret[0],btc_abs=abs(ret[0]),btc_control=np.median(abs(control[0])),
                alt_abs=np.median(abs(ret[1:])),alt_control=np.median(np.median(abs(control[1:]),axis=0)),
                up_pct=100*np.mean(ret[1:]>0)))
    df=pd.DataFrame(results)
    df.to_csv(ROOT/'lab_news.csv',index=False,float_format='%.6f')
    print(df.groupby('minutes').median(numeric_only=True).to_string())
if __name__=='__main__':
    event_study(read_signals()[1])
    with ProcessPoolExecutor(5) as pool:print(len([x for x in pool.map(read_future,coins.symbol) if x]))

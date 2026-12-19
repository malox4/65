"""Reproduce the historical London OB portfolio and separate each symbol."""
from .intraday import (pd,np,load,december,stamp,OFFSET,simulate,channels,confluence,
                       ProcessPoolExecutor,ROOT,DIR,NAMES)
from pathlib import Path
K=NAMES.index('ob_inside + order_block / London / swing')
coins=pd.read_csv(ROOT/'universe100.csv')
def generate(args):
    s,tick,early=args
    if early:
        files=[Path(f'obdata/{s}USDT-15m-2026-{m:02}.zip') for m in (6,7)]
        if not all(f.exists() for f in files): return s,None,[]
        bars=np.vstack([pd.read_csv(f,header=None,usecols=[0,1,2,3,4,5,7],dtype=float).values for f in files])
        bars[:,0]//=1000000
        if not np.array_equal(bars[:,0],np.arange(stamp(6),stamp(8),900)):return s,None,[]
        start,end=stamp(6,12),stamp(8)
    else:
        bars=np.concatenate([load(s),december(s)])
        start,end=stamp(8,12),stamp(12,18)
    t,o,h,l,c,v,q=bars.T
    assert np.isfinite(bars).all() and ((l>0)&(l<=np.minimum(o,c))&(h>=np.maximum(o,c))&(v>=0)).all()
    market=(int(t[0]),bars[:,1:5],None,None)
    if not early and (DIR/'intraday.csv').exists():return s,market,[]
    sig,_,atr=channels(bars,tick,s)
    x=confluence(sig['ob_inside'],sig['order_block'])
    hour=t//3600%24
    vol=pd.Series(q).rolling(96).sum().values
    rows=[(K,int(t[i])+900,-vol[i],s,int(x[i]),atr[i]/o[i+1])
        for i in np.flatnonzero((x!=0)&(hour>=7)&(hour<16)&(t+900>=start-OFFSET)&(t+900<end-OFFSET))]
    return s,market,rows

def run(early,raw=False):
    market={}; rows=[]
    with ProcessPoolExecutor(6) as pool:
        for s,m,r in pool.map(generate,[(s,t,early) for s,t in zip(coins.symbol,coins.tick)]):
            if m is not None: market[s]=m
            rows.extend(r)
    if not early and (DIR/'intraday.csv').exists():
        d=pd.read_csv(DIR/'intraday.csv')
        rows=list(d[d['0']==K].itertuples(index=False,name=None))
    rows.sort()
    print('coverage',len(market),set(coins.symbol)-set(market),flush=True)
    if raw: return rows,market
    portfolio=simulate(rows,8,market)
    single=pd.concat([simulate([r for r in rows if r[3]==s],8,market) for s in market],ignore_index=True)
    return portfolio,single

def report(p,d,tag):
    if tag=='main': assert abs(p.loc[p.entry>='2026-11-01','R'].sum()-31.1903168)<1e-5
    for f in (d,p):
        f['month']=f.entry.dt.month
        f['hour']=f.entry.dt.hour
    by=d.groupby('symbol')
    a=by.R.agg(['size','sum','max']).rename(columns={'size':'trades','sum':'net','max':'best'})
    a['without_best']=a.net-a.best
    a['stress']=by.stress.sum()
    a['long']=d[d.side==1].groupby('symbol').R.sum()
    a['short']=d[d.side==-1].groupby('symbol').R.sum()
    m=d.pivot_table(index='symbol',columns='month',values='R',aggfunc='sum')
    a['months_positive']=(m>0).sum(axis=1)
    a['months_active']=m.count(axis=1)
    a=a.join(m.add_prefix('month_'))
    a['portfolio']=p.groupby('symbol').R.sum()
    a['portfolio_n']=p.groupby('symbol').size()
    if tag=='main':
        a['aug_oct']=m[[8,9,10]].sum(axis=1)
        a['nov_dec']=m[[11,12]].sum(axis=1)
        a['portfolio_nov_dec']=p[p.month>=11].groupby('symbol').R.sum()
    a.sort_values('net',ascending=False).to_csv(ROOT/f'ob_{tag}.csv',float_format='%.5f')
    groups=[]
    for name,f in [('portfolio',p),('independent',d)]:
        for keys in [['month'],['month','side'],['month','hour']]:
            g=f.groupby(keys).agg(n=('R','size'),net=('R','sum'),stress=('stress','sum')).reset_index()
            g['mode']=name
            groups.append(g)
    pd.concat(groups).to_csv(ROOT/f'ob_{tag}_groups.csv',float_format='%.5f',index=False)
    print(a.head(6).round(2).to_string(),flush=True)
    print(p.groupby(['month','side']).R.sum().unstack().round(2),flush=True)
    print(d.groupby(['month','side']).R.sum().unstack().round(2),flush=True)
    print(p.groupby('month').agg({'R':['size','sum'],'stress':'sum'}))
    print('positive',sum(a.net>0),sum(a.without_best>0),sum(a.stress>0),a.months_positive.value_counts())
if __name__=='__main__':
    import sys
    early='early' in sys.argv
    report(*run(early),'early' if early else 'main')

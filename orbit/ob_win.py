"""Search on Aug-Oct only. Test locked choice in both other windows."""
from .ob_coins import run,ROOT,OFFSET,stamp,pd,np
from .intraday import PROFILES,fill
from itertools import product
from functools import lru_cache

@lru_cache(None)
def source(early):
    return run(early,True)

def replay(early,locked=None):
    rows,market=source(early)
    filters={}
    def momentum(symbol,t,n):
        start,bars,*_=market[symbol]
        i=(t-start)//900
        return bars[i-1,3]/bars[i-n-1,3]-1
    for idx,row in enumerate(rows):
        _,t,negvol,s,d,a=row
        hour=(t//3600+5)%24
        tags=['all','long' if d>0 else 'short','early' if hour<16 else 'late',
              'liquid' if -negvol>=10000000 else 'thin','active' if a>=.005 else 'quiet']
        for coin,key in [(s,'coin'),('BTC','btc')]:
            for n in [4,16,96]:
                tags.append(key+str(n)+('trend' if d*momentum(coin,t,n)>0 else 'fade'))
        for tag in tags:filters.setdefault(tag,[]).append(idx)
    @lru_cache(None)
    def trade(idx,m,tp,h):
        old=PROFILES['swing']
        try:
            PROFILES['swing']=(m,tp,96)
            return fill(rows[idx],h,market)
        finally:
            PROFILES['swing']=old
    def ledger(key):
        tag,m,tp,h=key
        active={}; trades=[]
        for idx in filters[tag]:
            _,t,_,s,_,_=rows[idx]
            if locked is None and t>=stamp(11)-OFFSET:break
            active={coin:end for coin,end in active.items() if end>t}
            if s in active or len(active)>=5:continue
            r=trade(idx,m,tp,h)
            active[s]=r[1];trades.append(r)
        return pd.DataFrame(trades,columns=['entry','exit','symbol','side','reason','R','stress'])
    if locked is None:
        trials=[]
        for key in product(sorted(filters),[1.5,3],[.5,.75,1,1.5,2,3],[2,4,8]):
            f=ledger(key)
            trials.append([*key,len(f),(f.R>0).mean(),f.R.sum(),f.stress.sum()])
        a=pd.DataFrame(trials,columns='filter atr target hours n winrate net stress'.split())
        a=a.sort_values(['winrate','net'],ascending=False)
        a.to_csv(ROOT/'ob_grid.csv',index=False,float_format='%.6f')
        q=a[(a.n>=100)&(a.stress>0)]
        print('eligible',len(q),q.head(),flush=True)
        if q.empty:raise ValueError('no candidate')
        return tuple(q.iloc[0,:4])
    f=ledger(locked)
    for col in ['entry','exit']:f[col]=pd.to_datetime(f[col]+OFFSET,unit='s')
    assert (f.entry.dt.date==f.exit.dt.date).all()
    return f

def stats(f):
    eq=np.r_[0,f.groupby('exit').R.sum().cumsum()]
    return dict(n=len(f),wins=(f.R>0).sum(),winrate=(f.R>0).mean(),net=f.R.sum(),stress=f.stress.sum(),
        dd=max(np.maximum.accumulate(eq)-eq),symbols=f.symbol.nunique(),positive_symbols=(f.groupby('symbol').R.sum()>0).sum())
if __name__=='__main__':
    choice=replay(False)
    base=replay(False,choice)
    early=replay(True,choice)
    frames={'train':base[base.entry.dt.month<11],'later':base[base.entry.dt.month>=11],'earlier':early}
    summary=pd.DataFrame({k:stats(f) for k,f in frames.items()}).T
    print(choice,summary.to_string())
    summary.to_csv(ROOT/'ob_score.csv',float_format='%.6f')
    full=pd.concat([early,base])
    print(full.groupby(full.entry.dt.month).R.agg(['sum','size',lambda x:(x>0).mean()]))
    table=pd.concat([f.groupby('symbol').R.agg(['size','sum',lambda x:(x>0).sum()]).set_axis([k+'_n',k+'_R',k+'_wins'],axis=1) for k,f in frames.items()],axis=1)
    table.reindex(pd.read_csv(ROOT/'universe100.csv').symbol).to_csv(ROOT/'ob_win_coins.csv',float_format='%.6f')

    results=[]
    for key in [('short',1.5,.5,8),('late',3,1.5,8),('all',3,3,8)]:
        for old in [True,False]:
            f=replay(old,key)
            for month,batch in f.groupby(f.entry.dt.month):
                results.append(dict(strategy=key[0],month=month,**stats(batch)))
    pd.DataFrame(results).to_csv(ROOT/'ob_months.csv',index=False,float_format='%.6f')

"""One position, four-hour entry spacing, fixed notional, no real orders."""
from .lab_market import *
from functools import lru_cache
from collections import Counter
SYMS=coins.symbol.tolist()
BEGIN=stamp(8,7)-18000
CUT=stamp(10)-18000
END=stamp(12)-18000
WINDOW=(E>=BEGIN)&(E<END)
HORIZONS=[5,15,60,180]
def load_markets():
    global signals,spot,atr,volume,safe,eligible,regime,markets,ok
    signals,spot,high,low,atr,volume,eligible,safe,regime=read_signals()
    markets={};ok=np.zeros_like(eligible)
    for j,s in enumerate(SYMS):
        if pd.isna(PAIRS[s]):continue
        with np.load(DIR/f'perp_{s}.npz') as f:
            bars,ft,rate=f['bars'],f['ft'],f['rate']
        markets[j]=(bars,ft,rate)
        o,h,l,c,q=bars
        ok[j]=(q.reshape(-1,15).min(1)>0)&(q.reshape(-1,15).sum(1)>50000)
        ok[j]&=(h.reshape(-1,15).max(1)/l.reshape(-1,15).min(1)<1.025)
        ok[j]&=(abs(c[14::15]/o[::15]-1)<.015)
    ok&=WINDOW&eligible&safe
def near_news(minutes):
    # Reject any planned trade that could overlap [-30,+60) minutes.
    return np.logical_or.reduce([(E+60*(1+minutes)>t-1800)&(E+60<t+3600) for t,_ in calendar])
def choose(x,mask):
    allowed=(x!=0)&mask
    best=np.where(allowed,volume,-1).argmax(axis=0)
    free=0
    for i in np.flatnonzero(allowed.any(axis=0)):
        if i<free:continue
        j=best[i]
        yield i,j,int(x[j,i])
        free=i+16
@lru_cache(maxsize=300000)
def trade(i,j,d,n,tp,delay=1):
    bars,ft,rate=markets[j]
    start=(i+1)*15+delay
    length=min(n,1440-int(minute[i])-delay)
    assert length>0
    o,h,l,c,q=bars[:,start:start+length]
    p=o[0]; risk=max(.006,1.5*atr[j,i])
    stop=p*(1-d*risk); target=p*(1+d*tp*risk)
    hits=np.flatnonzero(((l<=stop)|(h>=target)) if d==1 else ((h>=stop)|(l<=target)))
    k=int(hits[0]) if len(hits) else length-1
    if len(hits) and (l[k]<=stop if d==1 else h[k]>=stop):
        out=min(o[k],stop) if d==1 else max(o[k],stop)
        why='stop'
    elif len(hits):out=target;why='target'
    else:out=c[k];why='time'
    funding=-d*rate[np.searchsorted(ft,start,side='right'):np.searchsorted(ft,start+k,side='right')].sum()
    gross=10000*d*(out/p-1)
    fees=6*(1+out/p)
    net=gross+10000*funding-fees
    extreme=h[:k+1].max()/l[:k+1].min()>=1.03
    return (i,j,d,k+1,p,out,why,gross,10000*funding,fees,net,extreme,q[0])
def score(rows):
    if not rows:return [0]+[np.nan]*10
    a=np.array([r[10] for r in rows])
    fees=np.array([r[9] for r in rows])
    calm=np.array([not r[11] for r in rows])
    eq=np.r_[0,a.cumsum()]
    return [len(rows),100*(a>0).mean(),a.mean(),a.sum(),(a+fees).sum(),(a-fees).sum(),
            (np.maximum.accumulate(eq)-eq).max(),a.sum()-a.max(),calm.sum(),a[calm].sum(),a[a>0].sum()/max(1e-9,-a[a<0].sum())]
metrics='n win_pct avg_bp net_bp gross_funded_bp double_cost_bp dd_bp minus_best_bp calm_n calm_bp profit_factor'.split()
def grid():
    rows=[]
    for name,x in signals.items():
        for n in HORIZONS:
            for no_news in [True,False]:
                chosen=list(choose(x,ok&~near_news(n) if no_news else ok))
                for tp in [1,2]:
                    deals=[trade(i,j,d,n,tp) for i,j,d in chosen]
                    train=[r for r in deals if E[r[0]]<CUT]
                    test=[r for r in deals if E[r[0]]>=CUT]
                    rows.append([name,n,tp,no_news,*score(train),*score(test)])
    df=pd.DataFrame(rows,columns=['signal','minutes','tp','skip_news']+[p+m for p in ['fit_','test_'] for m in metrics])
    # No October/November performance is used in ranking.
    df['rank_score']=df.fit_net_bp/(100+df.fit_dd_bp)
    df=df.sort_values('rank_score',ascending=False)
    df.to_csv(ROOT/'lab_grid.csv',index=False,float_format='%.5f')
    return df

def logbook(row,delay=1):
    mask=ok&~near_news(row.minutes) if row.skip_news else ok
    selected=choose(signals[row.signal],mask)
    deals=[trade(i,j,d,row.minutes,row.tp,delay) for i,j,d in selected]
    df=pd.DataFrame(deals,columns='i j side duration entry exit reason gross_bp funding_bp cost_bp net_bp extreme entry_min_quote'.split())
    df['symbol']=[SYMS[j] for j in df.j]
    df['Tashkent']=pd.to_datetime(E[df.i]+18000+60*delay,unit='s')
    df['period']=np.where(E[df.i]<CUT,'fit','test')
    assert (df.Tashkent.diff().dropna()>=pd.Timedelta(hours=4)).all()
    assert (df.duration<=row.minutes).all()
    return df.drop(columns=['i','j'])
def main():
    load_markets()
    print(len(markets),len(signals),ok.sum(),flush=True)
    coverage=[]
    for name,x in signals.items():
        valid=(x!=0)&WINDOW
        coverage.append([name,valid.sum(),(valid&eligible&safe).sum(),(valid&ok).sum(),(valid&ok).any(axis=1).sum()])
    pd.DataFrame(coverage,columns='signal raw_spot liquid_calm_spot perp_events perp_symbols'.split()).to_csv(ROOT/'lab_coverage.csv',index=False)
    df=grid()
    pool=df[df.fit_n>=100]
    print(len(pool),len(pool[pool.fit_net_bp>0]),len(pool[pool.test_net_bp>0]),flush=True)
    print(pool.iloc[:5][['signal','minutes','tp','skip_news','fit_n','fit_net_bp','test_n','test_net_bp']].to_string())
    picks=[]
    for label,b in [('primary',pool),('win',pool.sort_values('fit_win_pct',ascending=False))]+[(str(n),pool[pool.minutes==n]) for n in HORIZONS]:
        row=b.iloc[0]
        print(label,row.signal,flush=True)
        book=logbook(row)
        if label=='primary':book.to_csv(ROOT/'lab_trades.csv',index=False,float_format='%.10g')
        for delay in [1,2]:
            f=logbook(row,delay)
            for key,part in f.groupby('period'):
                picks.append([label,row.signal,row.minutes,row.tp,row.skip_news,delay,key,len(part),part.net_bp.sum(),(part.net_bp>0).mean(),part[~part.extreme].net_bp.sum(),part.net_bp.sum()-part.cost_bp.sum()])
    pd.DataFrame(picks,columns='label signal minutes tp skip_news delay period n net_bp win_rate calm_bp double_cost_bp'.split()).to_csv(ROOT/'lab_picks.csv',index=False,float_format='%.5f')
if __name__=='__main__':main()

"""Run python -m orbit.scalp after python orbit/scalp_data.py. No order API."""
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
from .universe100 import ROOT, stamp, lag, roll, ema, signed, confluence

START=2*1440-300
END=61*1440-300
COINS=pd.read_csv(ROOT/'universe100.csv')
NAMES=['Sweep_Tape','DR_ST','OB_Tape','CHoCH_Pullback','OB_ST','Sweep_DR','Inside_Delta','Pullback_Tape']

def indicators(data,n,tick):
    def group(x): return x.reshape(-1,n)
    _,op,high,low,close,volume,quote,buy=data.T
    o=op[::n]; c=close[n-1::n]
    h=group(high).max(1); l=group(low).min(1)
    v=group(volume).sum(1); delta=group(buy).sum(1)*2-v
    entry=np.arange(n,len(data)+1,n)
    slow=close[14::15]
    trend=np.r_[0,np.sign(ema(slow,20)-ema(slow,50))][entry//15]
    prev=lag(c); prev[0]=c[0]
    a=pd.Series(np.maximum(h,prev)-np.minimum(l,prev)).ewm(alpha=1/14,adjust=False).mean().values
    mid=(h+l)/2
    width=np.maximum(h-l,tick)
    bottom=(np.minimum(o,c)-l)/width
    top=(h-np.maximum(o,c))/width
    loud=v>1.3*roll(v,20)
    def reversal(mask,w):
        return signed(mask&(bottom>=w)&(c>mid),mask&(top>=w)&(c<mid))
    tape=reversal(loud|(v/width>1.5*roll(v/width,20)),.30)
    dr=reversal(loud,.65)
    lo=lag(roll(l,20,'min')); hi=lag(roll(h,20,'max'))
    sweep=signed((l<lo)&(c>lo)&(c>o),(h>hi)&(c<hi)&(c<o))
    fast=ema(c,20); base=ema(c,50)
    pull=signed((fast>base)&(l<=fast)&(c>fast)&(c>o),(fast<base)&(h>=fast)&(c<fast)&(c<o))
    def pivots(x):
        p=lag(x,3)
        idx=np.flatnonzero((p==roll(x,7,'max'))&(p>roll(x,3,'max')))
        j=np.searchsorted(idx,np.arange(len(x)),side='right')
        vals=np.r_[np.nan,p[idx]]
        return vals[j],vals[np.maximum(j-1,0)]
    H,H0=pivots(h); L,L0=pivots(-l)
    change=signed((H<H0)&(L>L0)&(c>H)&(prev<=H),(H>H0)&(L<L0)&(c< -L)&(prev>= -L))
    inside=(lag(h)<lag(h,2))&(lag(l)>lag(l,2))
    breakout=signed(inside&(c>lag(h,2))&(delta>0)&loud,inside&(c<lag(l,2))&(delta<0)&loud)
    impulse=signed((c-o>=1.3*a)&(c>lag(h))&(prev<lag(o)),(o-c>=1.3*a)&(c<lag(l))&(prev>lag(o)))
    ob=np.zeros_like(impulse); st=np.ones_like(ob)
    upper=mid+2.5*a; lower=mid-2.5*a
    zone=0
    for i in range(1,len(c)):
        if prev[i]<=upper[i-1]: upper[i]=min(upper[i],upper[i-1])
        if prev[i]>=lower[i-1]: lower[i]=max(lower[i],lower[i-1])
        st[i]=1 if c[i]>upper[i-1] else -1 if c[i]<lower[i-1] else st[i-1]
        if zone:
            if (zone==1 and l[i]<=h[z]) or (zone==-1 and h[i]>=l[z]):
                if (zone==1 and c[i]>=l[z]) or (zone==-1 and c[i]<=h[z]): ob[i]=zone
                zone=0
        if impulse[i]: zone=impulse[i]; z=i-1
    signals=[confluence(sweep,tape),dr*(dr==st),confluence(ob,tape),confluence(change,pull),
             ob*(ob==st),confluence(sweep,dr),breakout,confluence(pull,tape)]
    for k,s in enumerate(signals):
        j=np.flatnonzero((entry>=START)&(entry<END)&(s!=0)&(s==trend)&(v>0))
        yield k,entry[j],s[j],a[j]

def prepare(i):
    r=COINS.iloc[i]
    data=np.vstack([pd.read_csv(f'scalp/{r.symbol}USDT-1m-2026-{m}.zip',header=None,
        usecols=[0,1,2,3,4,5,7,9],dtype=float).values for m in [10,11]])
    t,o,h,l,c,v,q,b=data.T
    assert np.array_equal(t,np.arange(stamp(10),stamp(12),60)*1000000),r.symbol
    assert np.isfinite(data).all() and ((l>0)&(h>=np.maximum(o,c))&(l<=np.minimum(o,c))&(v>=0)).all()
    turnover=roll(q,1440,'sum')
    events=[]
    for n in [1,3,5]:
        for k,e,s,a in indicators(data,n,r.tick):
            events.append(np.column_stack([np.full(len(e),n),np.full(len(e),k),e,-turnover[e-1],np.full(len(e),i),s,a]))
    return data[:,1:5].copy(),np.vstack(events)

def simulate(events,limit):
    active={}; net=np.zeros(59); costs=np.zeros(59); counts=np.zeros(59,int)
    for t,i,side,atr in events:
        if active.get(i,-1)>=t: continue
        active={k:end for k,end in active.items() if end>=t}
        if len(active)>=5: continue
        bars=prices[i]; p=bars[t,0]; risk=max(.003*p,1.5*atr)
        day=(t-START)//1440
        for j in range(t,min(t+limit,START+(day+1)*1440)):
            o,h,l,c=bars[j]
            if side*(o-p)<=-risk: out=o; break
            if (l<=p-risk if side>0 else h>=p+risk): out=p-side*risk; break
            if (h>=p+2*risk if side>0 else l<=p-2*risk): out=p+side*2*risk; break
        else: out=c
        active[i]=j
        cost=.0005*(p+out)/risk
        net[day]+=side*(out-p)/risk-cost
        costs[day]+=cost; counts[day]+=1
    return net,costs,counts

def evaluate(key):
    n,k=key
    e=frame[(frame.n==n)&(frame.k==k)].sort_values(['t','priority','coin'])
    rows=[]
    for mode in ['both','long']:
        a=e if mode=='both' else e[e.side>0]
        events=list(a[['t','coin','side','atr']].itertuples(index=False,name=None))
        for limit in [1,3,5,15,30]:
            net,cost,count=simulate(events,limit)
            row=dict(mix=NAMES[k],tf=n,minutes=limit,mode=mode)
            for label,s in [('oct',slice(0,29)),('nov',slice(29,None))]:
                d=net[s]; fees=cost[s].sum()
                for name,x in dict(trades=count[s].sum(),gross=d.sum()+fees,net=d.sum(),stress=d.sum()-fees,
                                   plus=(d>0).sum(),minus=(d<0).sum(),median=np.median(d),worst=d.min()).items():
                    row[label+'_'+name]=x
            rows.append(row)
    return rows

if __name__=='__main__':
    import multiprocessing as mp
    prices=[]; chunks=[]
    with ProcessPoolExecutor(6) as pool:
        for bars,events in pool.map(prepare,range(len(COINS))):
            prices.append(bars); chunks.append(events)
    frame=pd.DataFrame(np.vstack(chunks),columns='n k t priority coin side atr'.split()).astype({'t':int,'coin':int})
    print(len(frame),flush=True)
    with ProcessPoolExecutor(6,mp_context=mp.get_context('fork')) as pool:
        rows=sum(pool.map(evaluate,[(n,k) for n in [1,3,5] for k in range(len(NAMES))]),[])
    pd.DataFrame(rows).to_csv(ROOT/'scalp_results.csv',index=False,float_format='%.5f')

"""Closed one-minute Binance UM candles only. Historical simulated entries."""
from pathlib import Path
import pandas as pd,numpy as np
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
ROOT=Path(__file__).parent
pairs=pd.read_csv(ROOT/'lab_pairs.csv').set_index('symbol').pair.dropna().to_dict()
pairs.update(XAU='XAUUSDT',XAG='XAGUSDT')
def read(s,m,k):
 folder='metals' if s in ['XAU','XAG'] and m>=8 else 'top/futures'
 return pd.read_csv(f'{folder}/{pairs[s]}-{k}-2026-{m:02d}.zip')
@lru_cache(4)
def btc(m):return read('BTC',m,'1m').close.values
def lag(x,n=1):return np.r_[np.full(n,np.nan),x[:-n]]
def roll(x,n,k='mean'):return getattr(pd.Series(x).rolling(n),k)().values
def setups(a,b):
 o,h,l,c,q,buy=a
 t=np.arange(len(c))
 rv=q/np.maximum(1,lag(roll(q,60)))
 sma=lambda n:pd.Series(c).ewm(span=n,adjust=False).mean().values
 trend=np.sign(sma(20)-sma(50))
 delta=2*buy/np.maximum(q,1)-1
 spread=np.maximum(h-l,c*1e-9)
 body=abs(c-o)/spread
 ok=(t>=1440)&(q>=100000)&(roll(q,1440,'sum')>=2e7)&(rv>=2)&((t+302)%1440<=1380)&((t+302)%1440>=2)
 ret=c/lag(c,5)-1
 br=b/lag(b,5)-1
 events=[]
 for d in [1,-1]:
  lo=l if d==1 else -h
  wick=(np.minimum(d*o,d*c)-lo)/spread
  sweep=(lo<lag(roll(lo,30,'min')))&(d*c>lag(roll(lo,30,'min')))
  brake=(wick>=.4)&(body<=.55)
  push=(d*ret>=.012)&(d*(c-o)>0)
  reclaim=(d*(lag(c)/lag(c,6)-1)<=-.012)&(d*(c-o)>0)&(d*c>d*lag(o))
  for name,mask in [('brake',brake&sweep),('reclaim',reclaim),('momentum',push),('fade',d*ret<=-.012),('absorb',sweep&(d*delta<-.15)),('ema',push&(trend==d)&(d*delta>.15))]:
   i=np.flatnonzero(ok&mask)
   events.append(pd.DataFrame(dict(i=i,rule=name,d=d,rv=rv[i],cash=q[i],shock=abs(ret[i]),btc=d*br[i],strength=d*(ret[i]-br[i]),flow=d*delta[i],trend=d*trend[i],wick=wick[i],range=(spread/c)[i],last=c[i])))
 return pd.concat(events,ignore_index=True)
def replay(x,a,ft,r,delay):
 o,h,l,c=a[:4]
 j=x.i.values+delay;d=x.d.values;p=o[j]
 x['price']=p
 for sl,tp,n in [(.008,.006,15),(.012,.009,30),(.012,.012,30),(.016,.012,60),(.02,.02,60),(.024,.012,30)]:
  stop=p*(1-sl*d);goal=p*(1+tp*d)
  active=np.ones(len(j),bool);out=c[j+n-1].copy();carry=np.zeros(len(j))
  for k in range(n):
   z=np.where(active)[0];idx=j[z]+k
   if k:carry[z]+=r[idx]
   hit=np.where(d[z]>0,l[idx]<=stop[z],h[idx]>=stop[z])
   win=np.where(d[z]>0,h[idx]>=goal[z],l[idx]<=goal[z])
   out[z]=np.where(hit,np.where(d[z]>0,np.minimum(o[idx],stop[z]),np.maximum(o[idx],stop[z])),np.where(win,goal[z],out[z]))
   active[z[hit|win]]=False
  x[f'p{round(sl*1000)}_{round(tp*1000)}_{n}']=1000*d*(out/p-1-carry)-.6*(1+out/p)
 return x
def one(job):
 s,m=job
 try:
  df=read(s,m,'1m');f=read(s,m,'fundingRate')
  start=pd.Timestamp(2026,m,1)
  ix=df.open_time.values//60000
  assert np.array_equal(ix,int(start.timestamp()/60)+np.arange(start.days_in_month*1440))
  a=df[['open','high','low','close','quote_volume','taker_buy_quote_volume']].values.T
  assert np.isfinite(a).all() and (a[2]>0).all()
  ft=f.calc_time.values//60000-ix[0];r=np.zeros(len(ix))
  assert np.diff(np.r_[0,ft,len(ix)]).max()<=481
  r[ft]=f.last_funding_rate.values
 except (FileNotFoundError,AssertionError):
  print('skip',s,m,flush=True);return
 x=setups(a,btc(m));x=x[x.i+63<len(ix)].copy()
 x['s']=s;x['month']=m;x['t']=ix[x.i.values]+2
 for delay in [2,3]:
  replay(x.copy(),a,ft,r,delay).to_pickle(f'rare/{m}_{s}_{delay}.pkl')
if __name__=='__main__':
 import sys
 Path('rare').mkdir(exist_ok=True)
 with ProcessPoolExecutor(5) as pool:list(pool.map(one,[(s,int(m)) for m in sys.argv[1:] for s in pairs]))

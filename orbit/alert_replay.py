"""Replay timestamped unusual-volume alerts from a user-provided CSV. Never publishes input data."""
import numpy as np,pandas as pd
from pathlib import Path
from functools import lru_cache
@lru_cache(None)
def data(s):
 f=Path(f'top/perp_{s}.npz')
 if not f.exists():return None
 with np.load(f) as z: return z['bars'],z['ft'],z['rate']
@lru_cache(None)
def sig(s):
 with np.load(f'top/lab_{s}.npz') as z:return np.stack([z[k] for k in 'tape order_block ob_inside ultra choch trend_pullback vwap_reclaim matic DR liq_ob'.split()])
rows=[]; count=0; missing=set(); free={}
import argparse
cli=argparse.ArgumentParser()
cli.add_argument('events',help='Private CSV with local Tashkent entry timestamps and symbol, side (+1/-1)')
cli.add_argument('--out',default='top/alert_trades.csv')
args=cli.parse_args()
events=pd.read_csv(args.events,parse_dates=['entry']).sort_values('entry')
for dt,s,d in events[['entry','symbol','side']].itertuples(index=False,name=None):
   assert d in (-1,1)
   m=int((dt-pd.Timestamp('2026-08-01 05:00')).total_seconds()/60)+1
   count+=1
   z=data(s)
   if z is None:missing.add(s);continue
   if m<free.get(s,0) or m<240 or m+60>=z[0].shape[1]:continue
   free[s]=m+60
   b,ft,rate=z;o,h,l,c,q=b
   p=o[m]
   j=(m-1)//15
   recent=b[:,(j-15)*15:j*15].reshape(5,15,15)
   H=recent[1].max(axis=1);L=recent[2].min(axis=1);C=recent[3,:,-1]
   atr=np.mean(np.maximum(H[1:],C[:-1])-np.minimum(L[1:],C[:-1]))
   if Path(f'top/lab_{s}.npz').exists():
    votes=sig(s)[:,j-1]
    fvotes=(votes==d).sum();rvotes=(votes==-d).sum()
   else:fvotes=rvotes=0
   record={'entry':dt,'symbol':s,'side':d,'atr_pct':atr/p,'pre':d*(p/o[m-15]-1),'fvotes':fvotes,'rvotes':rvotes}
   for side,name in [(d,'follow'),(-d,'fade')]:
    for n in [5,15,60]:
     k=m+n-1;out=c[k];fund=rate[(ft>m)&(ft<=k)].sum()
     record[f'{name}{n}']=1000*side*(out/p-1-fund)-.6*(1+out/p)
    for rr in [1,2,3]:
     stop=p-side*atr;tp=p+side*atr*rr
     for k in range(m,m+60):
      if (l[k]<=stop if side==1 else h[k]>=stop):out=min(stop,o[k]) if side==1 else max(stop,o[k]);break
      if (h[k]>=tp if side==1 else l[k]<=tp):out=tp;break
      out=c[k]
     fund=rate[(ft>m)&(ft<=k)].sum()
     record[f'{name}R{rr}']=1000*side*(out/p-1-fund)-.6*(1+out/p)
   rows.append(record)
x=pd.DataFrame(rows)
print('parsed',count,'eligible',len(x),'missing',missing,'symbols',x.symbol.nunique())
for k,v in [('all',x),('early',x[x.entry<'2026-11-09']),('late',x[x.entry>='2026-11-09'])]:
 print(k,len(v))
 for c in x.columns[7:]: print(c,round(v[c].sum(),2),round(100*(v[c]>0).mean(),1))
print('days',x.entry.dt.date.nunique());x.to_csv(args.out,index=False)

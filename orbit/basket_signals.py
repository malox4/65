"""Signal-only replay. Inputs are closed Binance spot M15 bars. Never sends orders."""
import numpy as np
from .universe100 import roll,lag,agg,atr
def signal(a,btc,s):
 t,o,h,l,c,_,q=a.T
 _,bo,bh,bl,bc,_,_=btc.T
 av=atr(agg(a,1),14)
 vol=q/np.maximum(1,lag(roll(q,20)))
 ok=(q>10000)&(roll(q,96,'sum')>=1e6)
 last={1:-99,-1:-99}
 out=[]
 for d in (1,-1):
  low=l if d==1 else -h
  bmin=bl if d==1 else -bh
  mask=(np.minimum(bmin,lag(bmin))<lag(roll(bmin,32,'min'),2))&(np.minimum(low,lag(low))>lag(roll(low,32,'min'),3)+.3*av)&(d*(bc-bo)>0)&(d*(c-o)>0)
  risk=d*c-roll(low,7,'min')+.1*av
  mask&=(risk>=.3*av)&(risk<=4*av)&(risk>=.0015*c)&(risk<=.05*c)
  for i in np.flatnonzero(mask):
   if i<60 or i-last[d]<4:continue
   last[d]=i
   if i<671 or not ok[i] or d*(bc[i]-bc[i-4])<=0:continue
   if (int(t[i])+900+18000)%86400>22*3600+2700:continue
   out.append((i+2,s,vol[i],d,av[i]/c[i]))
 return out

from .universe100 import pd,ROOT,Path
cache=Path('basket')
from .lab_market import PAIRS
def screen(spot):
 btc=spot['BTC']
 picks={}
 for s in sorted(spot):
  a=spot[s]
  if pd.isna(PAIRS[s]) or not np.array_equal(a[:,0],btc[:,0]):continue
  for j,symbol,rv,d,risk in signal(a,btc,s):

   ts=int(a[j-2,0])+1800
   if ts not in picks or picks[ts][1]<rv:picks[ts]=(symbol,rv,d,risk)
 free=0
 for ts in sorted(picks):
  if ts<free:continue
  free=ts+3600
  yield ts,*picks[ts]
def levels(price,side,atr_fraction):
 return price*(1-2*side*atr_fraction),price*(1+3*side*atr_fraction)
if __name__=='__main__':
 spot={s:np.load(cache/f'{s}.npz')['a'] for s in PAIRS.dropna().index}
 df=pd.DataFrame(screen(spot),columns='ts symbol volume side risk'.split())
 df['time']=pd.to_datetime(df.ts,unit='s')+pd.Timedelta(hours=5)
 df=df[df.time<'2026-12-18'].reset_index(drop=True)
 ref=pd.read_csv(ROOT/'basket_trades.csv',parse_dates=['time'])
 print(len(df),len(ref))
 keys=['time','symbol','side']
 print(df.merge(ref,how='outer',on=keys,indicator=True)._merge.value_counts())

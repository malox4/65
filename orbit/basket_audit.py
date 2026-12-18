from .basket import *
from .lab_signals import DIR
from .sweep_dec import get,PAIRS,quote
from concurrent.futures import ThreadPoolExecutor
def pick(venue,key):
 frames=[]
 for s in ([venue] if venue.startswith('X') else sorted(coins.symbol)):
  x=pd.read_pickle(cache/f'{s}.pkl')
  frames.append(x[(x.rule==key)&(x.venue==venue)])
 x=pd.concat(frames).sort_values(['time','volume','symbol'],ascending=[True,False,True])
 keep=[];free=0
 for row in x.itertuples(index=False):
  if row.time>=free:keep.append(row);free=row.time+3600
 return pd.DataFrame(keep)
def minute(row):
 s=row.symbol;t=int(row.time);p=row.price;d=row.side
 if t>=stamp(12):
  pair=quote(PAIRS[s])
  raw=get(s,'minute'+str(t),f'klines?symbol={pair}&interval=1m&startTime={t*1000}&limit=60')
  assert np.array_equal([k[0] for k in raw],np.arange(t,t+3600,60)*1000)
  o,h,l,c=np.array([list(map(float,k[1:5])) for k in raw]).T
 else:
  m=(t-stamp(8))//60
  o,h,l,c=np.load(DIR/f'perp_{s}.npz')['bars'][:4,m:m+60]
 assert o[0]==p
 z=np.load(cache/f'{s}.npz');ft=z['ft']//60;rates=z['r']
 res={}
 for mult in [1,1.5,2]:
  for rr in [1,1.5,2,3]:
   risk=abs(p-row.stop)*mult/1.5;sl=p-d*risk;tp=p+d*rr*risk
   for k in range(60):
    if (l[k]<=sl if d>0 else h[k]>=sl):out=min(sl,o[k]) if d>0 else max(sl,o[k]);break
    if (h[k]>=tp if d>0 else l[k]<=tp):out=tp;break
    out=c[k]
   fund=rates[(ft>t//60)&(ft<=t//60+k)].sum()
   res[f's{mult}_r{rr}']=1000*d*(out/p-1-fund)-.6*(1+out/p)
 return res
if __name__=='__main__':
 from .lab_signals import DIR
 x=pick('perp','btc_divergence+btc')
 print(len(x),x.usd.sum(),flush=True)
 x.to_csv('top/btc_pick.csv',index=False)
 with ThreadPoolExecutor(8) as pool:y=pd.DataFrame(list(pool.map(minute,x.itertuples(index=False))))
 x['time']=pd.to_datetime(x.time,unit='s')+pd.Timedelta(hours=5)
 x['minute_usd']=y['s1.5_r2']
 x["wide_usd"]=y["s2_r1.5"]
 x["wide_stop"]=x.price+(x.stop-x.price)*4/3
 y.groupby(x.time.dt.month).sum().T.to_csv(ROOT/"basket_exits.csv",float_format="%.6f")
 x.to_csv(ROOT/'basket_trades.csv',index=False,float_format='%.9g')
 print(y.groupby(x.time.dt.month).sum().T.round(2))
 print(y.sum(),flush=True)

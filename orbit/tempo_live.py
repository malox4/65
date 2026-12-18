"""Read-only snapshot for a current 12h slot. Nothing is sent to the broker."""
from .rare_m1 import *
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen
from urllib.parse import quote
import json,time
def get(q):
 with urlopen('https://fapi.binance.com/fapi/v1/'+q,timeout=18) as r:return json.load(r)
def fetch(job):
 s,cut=job;start=(cut+300)//720*720-300
 frames=[]
 for end,n in [(cut,1500),(cut-1500,max(1,cut-start+10))]:
  for _ in range(2):
   try:
    z=get(f'klines?symbol={quote(pairs[s])}&interval=1m&limit={n}&endTime={end*60000-1}')
    assert len(z)==n
    frames=z+frames;break
   except Exception:pass
  else:return s,None
 x=np.array(frames,dtype=float)
 if not np.array_equal(x[:,0]//60000,np.arange(cut-len(x),cut)):return s,None
 return s,x[:,[1,2,3,4,7,10]].T
def screen(data,cut):
 start=(cut+300)//720*720-300
 rows=[];hits=[]
 for s,a in data.items():
  if a is None:continue
  o,h,l,c,q,b=a
  rv=q/np.maximum(1,lag(roll(q,60)))
  r=c/lag(c,5)-1
  ema=lambda n:pd.Series(c).ewm(span=n,adjust=False).mean().values
  buy=b/np.maximum(1,q)
  day=roll(q,1440,'sum')
  green=c>o
  wick=(np.minimum(c,o)-l)/np.maximum(h-l,c*1e-9)
  trend=ema(20)>ema(50)
  rows.append([s,c[-1],r[-1]*100,rv[-1],buy[-1]*100,wick[-1]*100,q[-1],day[-1],green[-1],trend[-1]])
  ep=np.arange(len(c))+cut-len(c)+2
  valid=(ep>=start)&(ep<start+720)&((ep+300)%1440>=2)&((ep+300)%1440<=1380)&(rv>=3)&(q>=1e5)&(day>=2e7)
  for d in [1,-1]:
   shadow=wick if d==1 else (h-np.maximum(c,o))/np.maximum(h-l,c*1e-9)
   mask=valid&(d*r>=.02)&(d*(c-o)>0)&(d*(ema(20)-ema(50))>0)&(d*(2*buy-1)>.15)&(shadow>=.4)
   for i in np.flatnonzero(mask):hits.append((int(ep[i]),-float(rv[i]),s,d))
 x=pd.DataFrame(rows,columns='s close change5 rv buyer wick cash day green trend'.split())
 return x.sort_values('change5',ascending=False),sorted(hits)
def precheck(job):
 s,cut=job
 n=(cut+300)%720+66
 try:
  z=get(f'klines?symbol={quote(pairs[s])}&interval=1m&limit={n}&endTime={cut*60000-1}')
  x=np.array(z,dtype=float)
  assert np.array_equal(x[:,0]//60000,np.arange(cut-n,cut))
  a=x[:,[1,2,3,4,7,10]].T
  o,h,l,c,q,b=a
  valid=(q>=100000)&(abs(c/lag(c,5)-1)>=.02)&(q>=3*lag(roll(q,60)))
  if valid.any():return fetch(job)
  return s,a
 except Exception:return s,None
def snapshot():
 now=get('time')['serverTime']//60000
 with ThreadPoolExecutor(14) as pool:data=dict(pool.map(precheck,[(s,now) for s in pairs if s not in ['XAU','XAG']]))
 print('snapshot',pd.Timestamp(now+300,unit='m'),'missing',[s for s,a in data.items() if a is None])
 if not any(a is not None for a in data.values()):print('WAIT');return
 x,hits=screen(data,now)
 print(x[['s','close','change5','rv','buyer','wick','cash']].head(7).round(5).to_string(index=False))
 print('hits',hits[:3])
 fresh=get('time')['serverTime']//60000==now
 print('PAPER ONLY' if fresh and len(x)==96 and hits and hits[0][0]==now+1 and hits[0][3]==1 and (now+1+300)%720>=61 else 'WAIT')
 x['closed_by_tashkent']=pd.Timestamp(now+300,unit='m')
 x.to_csv('tempo_now.csv',index=False)
if __name__=='__main__':snapshot()

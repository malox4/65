from .guard_bars import *
ev=pd.read_csv(ROOT/'guard_events.csv')
macro=ev[~ev.type.str.startswith('bin')].minute.values
news=ev[ev.type.str.startswith('bin')].minute.values
def recent(t,e,w):
 i=np.searchsorted(e,t,side='right')-1
 return (i>=0)&(t-e[i]<=w)
def signal(path):
 m,s=path.stem.split('_');m=int(m)
 a=bars(m,s);n=a.shape[1];ts=int(pd.Timestamp(2026,m,1).timestamp()/60)
 b=bars(m,'BTC')[3]
 rec=[]
 for tf in [1,3,5,15,30,60,120,240]:
  O,H,L,C,Q,B,_=a.reshape(7,-1,tf)
  o=O[:,0];h=H.max(1);l=L.min(1);c=C[:,-1];q=Q.sum(1);delta=2*B.sum(1)/np.maximum(q,1)-1
  rv=q/np.maximum(1,lag(roll(q,20)))
  j=np.arange(tf,n+1,tf)+1;t=j+ts
  ema=lambda k:pd.Series(c).ewm(span=k,adjust=False).mean().values
  trend=ema(20)-ema(50)
  tr=np.maximum(h,lag(c))-np.minimum(l,lag(c))
  atr=lag(roll(tr,14))
  r=c/lag(c)-1
  btc=b[tf-1::tf];br=btc/lag(btc)-1
  valid=(j>=max(1440,50*tf))&(j+121<=n)&((t+300)%1440<=1320)&((t+300)%1440>=2)&(q>=1e5)&(roll(q,1440//tf,'sum')>=2e7)&(rv>=1.5)&(abs(r)>=.003)
  for d in (1,-1):
   lo=l if d==1 else -h;hi=h if d==1 else -l
   prior=lag(roll(lo,20,'min'))
   wick=(np.minimum(o*d,c*d)-lo)/np.maximum(h-l,1e-12)
   masks={'impulse':(r*d>=.007)&(rv>=3)&(d*delta>.15)&(d*trend>0),
    'sweep':(lo<prior)&(c*d>prior)&(wick>.35)&(c*d>o*d),
    'break':(c*d>lag(roll(hi,20,'max')))&(d*br>0)&(d*delta>.1),
    'fade':(d*r<-.008)&(rv>4)&(tr>2*atr),
    'relative':(d*(r-br)>.006)&(d*br<0)&(d*trend>0)}
   for k,mask in masks.items():
    z=np.flatnonzero(valid&mask)
    if len(z):rec.append(pd.DataFrame(dict(m=m,s=s,t=t[z],j=j[z],left=n-j[z],tf=tf,d=d,rule=k,rv=rv[z],move=r[z])))
 if rec:
  x=pd.concat(rec,ignore_index=True)
  x.to_pickle(path.with_suffix('.pkl'))
if __name__=='__main__':
 import sys
 with ProcessPoolExecutor(5) as ex:list(ex.map(signal,[p for m in sys.argv[1:] for p in cache.glob(f'{m}_*.npy')]))

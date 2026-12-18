"""Fast necessary-condition check, never generates a trade on its own."""
from .tempo_live import *
def check(job):
 s,t=job
 try:
  bars=get(f'klines?symbol={quote(pairs[s])}&interval=1m&limit=65&endTime={t*60000-1}')
  a=np.array(bars,dtype=float)
  assert np.array_equal(a[:,0]//60000,np.arange(t-65,t))
  o,h,l,c,q,b=a[:,[1,2,3,4,7,10]].T
  return s,c[-1],100*(c[-1]/c[-6]-1),q[-1]/max(1,q[-61:-1].mean()),100*b[-1]/max(q[-1],1),100*(min(o[-1],c[-1])-l[-1])/max(1e-10,h[-1]-l[-1]),q[-1],c[-1]>o[-1]
 except Exception:return None
if __name__=='__main__':
 now=get('time')['serverTime']//60000
 with ThreadPoolExecutor(14) as pool:rows=list(pool.map(check,[(s,now) for s in pairs if s not in ['XAU','XAG']]))
 x=pd.DataFrame([r for r in rows if r],columns='s price pct5 rel buyer wick volume green'.split()).sort_values('pct5',ascending=False)
 print(pd.Timestamp(now+300,unit='m'),len(x));print(x.head(6).round(5).to_string(index=False))
 print(x[x.s.isin(['ZRO','SENT','PYTH','VIRTUAL','BTC','ETH','SOL'])].round(6).to_string(index=False))
 print('candidates',x.query('pct5>=2 and rel>=3 and buyer>57.5 and wick>=40 and volume>=100000 and green').s.tolist())
 x['asof']=pd.Timestamp(now+300,unit='m');x.to_csv('tempo_last.csv',index=False)

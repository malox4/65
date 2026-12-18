from .lab_dec import *
from .sweep_dec import fetch,get
import glob
from concurrent.futures import ThreadPoolExecutor
cache=Path('basket');cache.mkdir(exist_ok=True)
def metal(s):
 def read(k):return pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f'metals/{s}USDT-{k}-*.zip'))])
 x=read('1m')
 assert np.array_equal(x.open_time.values//1000,np.arange(stamp(8),stamp(12),60))
 v=x[['open','high','low','close','volume','quote_volume','taker_buy_quote_volume']].values.reshape(-1,15,7)
 a=np.column_stack([T,v[:,0,0],v[:,:,1].max(1),v[:,:,2].min(1),v[:,-1,3],v[:,:,4:6].sum(1)])
 f=read('fundingRate')
 return a,v[:,:,6].sum(1),f.calc_time.values//1000,f.last_funding_rate.values
def build(s):
 dest=cache/f'{s}.npz'
 if dest.exists():return
 if s in ('XAU','XAG'):
  a,buy,ft,r=metal(s)
  bars=a.copy()
  tick=.01 if s=='XAU' else .001
 else:
  a=np.vstack([load(s),december(s)])
  tick=coins.set_index('symbol').loc[s,'tick']
  pages=sum([json.loads((DIR/f'{s}-dec{k}.json').read_text()) for k in [1,0]],[])
  buy=np.r_[np.concatenate([pd.read_csv(DIR/f'{s}USDT-15m-2026-{m:02}.zip',header=None,usecols=[10]).values[:,0] for m in range(8,12)]),[float(row[10]) for row in pages if row[0]>=stamp(12)*1000]]
  bars=np.empty((0,7));ft=r=np.array([])
  if pd.notna(PAIRS[s]):
   fetch(s)
   z=np.load(DIR/f'perp_{s}.npz')
   o,h,l,c,q=z['bars'].reshape(5,-1,15)
   bars=np.column_stack([T,o[:,0],h.max(1),l.min(1),c[:,-1],q.sum(1),q.sum(1)])
   more=sum([get(s,'bars'+str(k),'') for k in [1,0]],[])
   bars=np.vstack([bars,[[w[0]//1000,*map(float,w[1:6]),float(w[7])] for w in more if w[0]>=stamp(12)*1000]])
   fees=get(s,'fees','')
   ft=np.r_[z['ft']*60+stamp(8),[int(e['fundingTime'])//1000 for e in fees]]
   r=np.r_[z['rate'],[float(e['fundingRate']) for e in fees]]
 if len(bars):
  assert np.array_equal(a[:,0],bars[:,0]) and np.diff(ft).max()<=28900,s
 btc=np.vstack([load('BTC'),december('BTC')])[:len(a)]
 delta=2*buy/np.maximum(a[:,6],1e-10)-1
 rules,atr=extra(a,tick,s,btc,delta)
 np.savez(dest,a=a,bars=bars,ft=ft,r=r,atr=atr,delta=delta,**rules)
if __name__=='__main__':
 with ProcessPoolExecutor(6) as pool:list(pool.map(build,['XAU','XAG']+coins.symbol.tolist()))

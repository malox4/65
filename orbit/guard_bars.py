from .rare_m1 import *
cache=Path('guard');cache.mkdir(exist_ok=True)
def prep(job):
 m,s=job
 try:
  x=read(s,m,'1m');f=read(s,m,'fundingRate')
  t=x.open_time.values//60000
  start=pd.Timestamp(2026,m,1)
  assert np.array_equal(t,int(start.timestamp()/60)+np.arange(start.days_in_month*1440))
  ft=f.calc_time.values//60000-t[0]
  assert np.diff(np.r_[0,ft,len(t)]).max()<=481 and (np.diff(ft)>0).all()
  a=x[['open','high','low','close','quote_volume','taker_buy_quote_volume']].values.T
  assert np.isfinite(a).all() and (a[2]>0).all()
  r=np.zeros(len(t));r[ft]=f.last_funding_rate.values
  np.save(cache/f'{m}_{s}.npy',np.vstack([a,r]))
 except (FileNotFoundError,AssertionError):print('exclude',s,m,flush=True)
def bars(m,s):return np.load(cache/f'{m}_{s}.npy',mmap_mode='r')
if __name__=='__main__':
 import sys
 with ProcessPoolExecutor(4) as ex:list(ex.map(prep,[(int(m),s) for m in sys.argv[1:] for s in pairs]))

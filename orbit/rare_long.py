"""Reject the entire day when the first ranked setup is short."""
from .rare_select import *
def paper(x):
 a=x[(x.rule=='ema')&(x.rv>=3)&(x.shock>=.02)&(x.wick>.4)].drop_duplicates('day')
 return a[a.d==1].copy()
def report():
 x=paper(load(range(5,12)));y=paper(load(range(5,12),3))
 assert list(x.t)==list(y.t)
 x['usd']=x.p16_12_60
 x['delayed']=y.p16_12_60
 x['stop']=x.price*.984;x['target']=x.price*1.012
 for k,g in [('May',x[x.month==5]),('Jun-Nov',x[x.month>=6]),('All',x)]:
  print(k,np.round(score(g.usd),3),g.delayed.sum(),g.s.nunique())
 x[['time','s','price','stop','target','rv','cash','shock','flow','wick','usd','delayed']].to_csv(ROOT/'rare_long.csv',index=False,float_format='%.10g')
if __name__=='__main__':
 import sys
 if 'fetch' in sys.argv:
  from .rare_data import download,ThreadPoolExecutor
  with ThreadPoolExecutor(12) as pool:list(pool.map(download,[(p,5,k) for p in pairs.values() for k in ('1m','fundingRate')]))
 else:report()

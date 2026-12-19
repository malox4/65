from .rare_m1 import *
from itertools import product
def load(months,delay=2):
 a=pd.concat([pd.read_pickle(f) for m in months for f in sorted(Path('rare').glob(f'{m}_*_{delay}.pkl'))],ignore_index=True)
 a['day']=(a.t+300)//1440
 a['time']=pd.to_datetime((a.t+300+delay-2)*60,unit='s')
 return a.sort_values(['t','rv','s'],ascending=[True,False,True])
def grid(x):
 for rule,g in x.groupby('rule'):
  extra=dict(any=np.ones(len(g),bool),aligned=g.trend.values>0,opposite=g.trend.values<0,buy=g.flow.values>.2,sell=g.flow.values<-.2,wick=g.wick.values>.4,btc=g.btc.values>.001,quiet=abs(g.btc.values)<.0005,contrary=g.btc.values<-.001,large=g.cash.values>=1e6,long=g.d.values==1,short=g.d.values==-1)
  for rv,move,(k,v) in product([3,10,30,80],[0,.02,.04],extra.items()):
   mask=(g.rv.values>=rv)&(g.shock.values>=move)&v
   j=np.flatnonzero(mask)
   yield f'{rule}:{rv}:{move}:{k}',g.iloc[j[np.r_[True,np.diff(g.day.values[j])!=0]]] if len(j) else g.iloc[:0]
def score(x):
 y=x.values;n=len(y)
 if not n:return [0]*8
 w=(y>0).sum();p=w/n;z=1.96
 lower=(p+z*z/2/n-z*np.sqrt((p*(1-p)+z*z/4/n)/n))/(1+z*z/n)
 eq=np.r_[0,y.cumsum()]
 return [n,w,p,lower,y.sum(),y.sum()-1.2*n,y.sum()-max(y),max(np.maximum.accumulate(eq)-eq)]
cols='n wins precision lower net stress no_best dd'.split()
def fit():
 a=load([8,9,10])
 rows=[]
 for k,g in grid(a):
  if len(g)<15:continue
  for p in g.filter(regex='^p[0-9]').columns:
   rows.append([k,p,*score(g[p]),*(g.loc[g.month==m,p].sum() for m in (8,9,10))])
 r=pd.DataFrame(rows,columns=['key','exit',*cols,'aug','sep','oct'])
 r['rank']=r.lower+.01*r.stress/r.n
 good=r.query('aug>0 and sep>0 and oct>0 and stress>0 and no_best>0').sort_values('rank',ascending=False)
 print(len(r),len(good));print(good.head(8).round(3).to_string(index=False))
 good.to_csv(ROOT/'rare_fit.csv',index=False,float_format='%.6f')
if __name__=='__main__':fit()

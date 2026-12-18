"""Compare identical fade triggers with timestamps shifted within each UTC month."""
from .guard_news import *
def compare():
 x=pd.concat((pd.read_pickle(p) for p in cache.glob('*_*.pkl')),ignore_index=True)
 x=x[(x.rule=='fade')&(x.tf==240)].sort_values(['t','rv','s'],ascending=[True,False,True]).reset_index(drop=True)
 x['day']=(x.t+300)//1440
 a,v=paths(x);x['usd']=replay(x,a,v,cfg).usd
 e=pd.read_csv(ROOT/'guard_extended.csv')
 e=e[e.type.str.startswith('bin')].minute.values
 rg=np.random.default_rng(65)
 windows=[]
 for m in range(1,12):
  base=pd.Timestamp(2026,m,1);start=int(base.timestamp()/60);size=base.days_in_month*1440
  times=e[(e>=start)&(e<start+size)]-start
  windows.append((start,size,times))
 rows=[]
 for rep in range(1001):
  event=np.concatenate([start+np.sort((times+(rg.integers(1,size//1440)*1440 if rep else 0))%size) for start,size,times in windows])
  z=x[recent(x.t.values-1,event,60)].drop_duplicates('day')
  rows.append([rep,len(z),z.usd.sum(),z.usd.mean()])
 r=pd.DataFrame(rows,columns=['trial','n','net','mean'])
 print(r.iloc[0].to_dict(),r.iloc[1:]['mean'].quantile([.025,.5,.975]).to_dict(),sum(r.iloc[1:]['mean']>=r.iloc[0]['mean']))
 print('counts',x.groupby('m').s.size().to_dict())
if __name__=='__main__':compare()

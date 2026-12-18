from .level_guard import *
from .guard_bars import cache
def extract(path):
 m,s=path.stem.split('_');m=int(m)
 a=bars(m,s);c=a[3,4::5];q=a[4].reshape(-1,5).sum(1)
 z=trend(a,5);rv=q/np.maximum(lag(roll(q,20)),1)
 j=np.arange(5,len(a[3])+1,5)+1
 t=j+int(pd.Timestamp(2026,m,1).timestamp()/60)
 mask=(z==1)&(lag(z)==-1)&(j>=1440)&(j+62<len(a[3]))&(q>=100000)&(roll(q,288,'sum')>=2e7)&((t+300)%1440<=1380)&(rv>=1.5)
 return pd.DataFrame(dict(t=t[mask],s=s,m=m,j=j[mask],left=len(a[3])-j[mask],rv=rv[mask],last=c[mask],d=1))
def run_repeat():
 files=[p for p in cache.glob('*_*.npy') if p.stem.split('_')[1] not in ['XAU','XAG'] and int(p.stem.split('_')[0])<=11]
 with ProcessPoolExecutor(4) as ex:x=pd.concat(ex.map(extract,files),ignore_index=True)
 x=x.sort_values(['t','rv','s'],ascending=[True,False,True])
 rows=[]
 for guard in [False,True]:
  free=0;last={};ids=[];rep=[]
  for row in x.itertuples():
   if row.t<free:continue
   t,p=last.get(row.s,(-1e10,1))
   repeat=row.t-t<1440 and abs(row.last/p-1)<=.01
   if repeat and guard:continue
   ids.append(row.Index);rep.append(repeat);free=row.t+31;last[row.s]=row.t,row.last
  y=x.loc[ids].reset_index(drop=True)
  a,v=paths(y);r=replay(y,a,v,('fixed',1.6,1.2,30))
  for name,g in [('portfolio',r.usd),('repeated',r.usd[rep])]:
   if len(g):rows.append([guard,name,len(g),sum(g>0),g.mean()*.04,*perf(g)])
 z=pd.DataFrame(rows,columns='filter group n wins mean_at_40 end_balance dd_pct'.split())
 print(z);z.to_csv(ROOT/'level_repeat.csv',index=False)
if __name__=='__main__':run_repeat()

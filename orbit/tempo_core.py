from .tempo_check import *
def core(x):
 x=x[(x.rv>=3)&(x.shock>=.02)&(x.wick>=.4)].copy()
 x['mode']='impulse'
 rows=[]
 for lock in (31,61):
  ids=[];free=0
  for i,t in zip(x.index,x.t):
   if t>=free:ids.append(i);free=t+lock
  z=x.loc[ids].reset_index(drop=True)
  for n in ([15,30] if lock==31 else [60]):
   a=evaluate(z,n)
   for segment,v in [('fit',a[a.m<=8]),('test',a[a.m>8]),('all',a)]:
    rows.append([n,segment,*score(v.usd),v.late.sum(),v.minutes.median(),v.time.dt.date.nunique()])
   a.to_csv(ROOT/f'tempo_core{n}.csv',index=False,float_format='%.9g')
 r=pd.DataFrame(rows,columns=['max','period',*cols,'late','median','days'])
 print(r.round(3).to_string(index=False))
if __name__=='__main__':core(inputs())

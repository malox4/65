from .rare_select import *
def choose():
 f=pd.read_csv(ROOT/'rare_fit.csv')
 x=load([8,9,10,11]);y=load([8,9,10,11],3)
 a={k:g for k,g in grid(x) if k in set(f.key)}
 b={k:g for k,g in grid(y) if k in set(f.key)}
 rows=[]
 for k,p in zip(f.key,f.exit):
  g=a[k];h=b[k]
  assert list(g.t)==list(h.t)
  lo=min(score(z[p])[3] for z in [g,h])
  worst=min(score(z[p])[5] for z in [g,h])
  monthmin=min(z.groupby('month')[p].sum().min() for z in [g,h])
  rows.append([k,p,len(g),lo,worst,monthmin,g[p].sum(),h[p].sum(),(g[p]>0).mean(),(h[p]>0).mean()])
 r=pd.DataFrame(rows,columns='key exit n lower worst min_month net delay wr wr_delay'.split())
 r=r[(r.worst>0)&(r.min_month>0)&(r.n>=20)].sort_values(['lower','worst'],ascending=False)
 print(r.head(6).round(3).to_string(index=False))
 r.to_csv(ROOT/'rare_robust.csv',index=False)
if __name__=='__main__':choose()
def validate():
 f=pd.read_csv(ROOT/'rare_robust.csv')
 x=load(range(6,12));y=load(range(6,12),3)
 a={k:g for k,g in grid(x) if k in set(f.key)}
 b={k:g for k,g in grid(y) if k in set(f.key)}
 entries=[]
 for k,p in zip(f.key,f.exit):
  g=a[k].copy();h=b[k]
  assert list(g.t)==list(h.t)
  g['delayed']=h[p]
  g['usd']=g[p]
  sl,tp,n=map(int,p[1:].split('_'))
  g['stop']=g.price*(1-g.d*sl/1000)
  g['goal']=g.price*(1+g.d*tp/1000)
  g['key']=k
  for label,z in [('fit',g[g.month>=8]),('held',g[g.month<=7]),('all',g)]:
   print(k,label,np.round(score(z.usd),3),round(z.delayed.sum(),2))
  print(g.groupby('month').usd.agg(['size','sum']).round(2))
  entries.append(g)
 pd.concat(entries)[['key','time','s','d','rv','cash','shock','flow','wick','price','goal','stop','usd','delayed']].to_csv(ROOT/'rare_verified.csv',index=False,float_format='%.10g')

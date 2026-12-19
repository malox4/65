from .tempo import *
from .guard_exit import bars
def wait(x):
 out=[]
 for (m,s),idx in x.groupby(['m','s']).indices.items():
  o,h,l,c,q,b,f=bars(m,s)
  for i in idx:
   j=x.j.values[i];ref=c[j-2]
   for dip in [.003,.006,.01]:
    for k in range(j-1,j+5):
     if min(l[j-1:k+1])>ref*(1-dip):continue
     if c[k]>o[k] and c[k]>=ref*(1-dip) and c[k]<=ref*1.004 and q[k]>30000:
      out.append((i,dip,k+2));break
 z=pd.DataFrame(out,columns=['ix','dip','jj'])
 a=x.iloc[z.ix].reset_index(drop=True).copy()
 a['dip']=z.dip;a['t']+=z.jj-a.j;a['left']-=z.jj-a.j;a['j']=z.jj
 a['time']=pd.to_datetime(a.t+300,unit='m')
 return a.sort_values(['t','rv','s'],ascending=[True,False,True]).reset_index(drop=True)
def test():
 x=wait(inputs())
 rows=[];ids={}
 for dip in [.003,.006,.01]:
  for rv in (2,5):
   for move in (.012,.02):
    for wick in (0,.2,.4):
     ids[dip,rv,move,wick]=picks(x[x.dip==dip],rv,move,wick)
 y=exits(x.loc[sorted(set(sum(ids.values(),[])))].copy())
 y.to_pickle('tempowait.pkl')
 for k,j in ids.items():
  z=y.loc[j];z=z[z.m<=8]
  for col in [c for c in y if c.endswith('_0')]:
   p=z[col];late=z[col[:-1]+'1']
   rows.append([*k,col,*score(p),late.sum(),p[z.m<=4].sum(),p[z.m>4].sum()])
 r=pd.DataFrame(rows,columns=['dip','rv','move','wick','exit',*cols,'late','q1','q2'])
 r['rank']=r.lower+.01*(np.minimum(r.late,r.stress)-r.dd)/r.n
 r=r.sort_values('rank',ascending=False)
 r.to_csv(ROOT/'tempo_wait.csv',index=False,float_format='%.6f')
 print(r.query('n>=80 and stress>0 and q1>0 and q2>0 and late>0').head().round(3).to_string(index=False))
 print(r.head(3).round(3).to_string(index=False))
if __name__=='__main__':test()

from .guard_exit import paths,replay,ROOT
from .rare_select import load,np,pd,score,cols
def inputs():
 x=load(range(1,12))
 x=x[(x.rule=='ema')&(x.d==1)&~x.s.isin(['XAU','XAG'])].copy().reset_index(drop=True)
 x['m']=x.month;x['j']=x.i+2;x['left']=pd.to_datetime(x.t,unit="m").dt.days_in_month*1440-x.j
 return x
def picks(x,rv,move,wick):
 z=x[(x.rv>=rv)&(x.shock>=move)&(x.wick>=wick)]
 ids=[];free=0
 for i,t in zip(z.index,z.t):
  if t>=free:ids.append(i);free=t+31
 return ids
def exits(x):
 for delay in [0,1]:
  a,v=paths(x,delay)
  for n in (5,10,15,30):
   for s,p in [(1.6,1.2),(1.2,1.2),(1.6,1.6),(1.6,1),(1,.8)]:
    r=replay(x,a,v,('fixed',s,p,n),delay)
    x[f'{s}_{p}_{n}_{delay}']=r.usd.values
 return x
def run():
 x=inputs();print(len(x),flush=True)
 ids={}
 for rv in (2,3,5):
  for move in (.012,.015,.02):
   for wick in (.2,.3,.4):
    ids[rv,move,wick]=picks(x,rv,move,wick)
 y=exits(x.loc[sorted(set(sum(ids.values(),[])))].copy())
 y.to_pickle('tempo.pkl')
 rows=[]
 for k,j in ids.items():
  z=y.loc[j];z=z[z.m<=8]
  for col in [c for c in y if c.endswith('_0')]:
   p=z[col];late=z[col[:-1]+'1']
   rows.append([*k,col,*score(p),late.sum(),p[z.m<=4].sum(),p[z.m>4].sum()])
 r=pd.DataFrame(rows,columns=['rv','move','wick','exit',*cols,'late','q1','q2'])
 r['rank']=r.lower+.01*(np.minimum(r.late,r.stress)-r.dd)/r.n
 r=r.sort_values('rank',ascending=False)
 r.to_csv(ROOT/'tempo_fit.csv',index=False,float_format='%.6f')
 print(r.query('n>=100 and stress>0 and q1>0 and q2>0 and late>0').head().round(3).to_string(index=False))
 print(r.query('n>=100').head(4).round(3).to_string(index=False))
 print(r.query('rv==3 and wick==.4 and move==.02').head(3).round(3).to_string(index=False))
if __name__=='__main__':run()

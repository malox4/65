from .tempo_wait import *
def branch(x,y):
 a=x[(x.rv>=5)&(x.shock>=.012)&(x.wick>=.4)].copy();a['mode']='impulse'
 b=y[(y.rv>=2)&(y.shock>=.02)&(y.wick>=.4)&(y.dip==.006)].copy();b['mode']='reclaim'
 return pd.concat([a,b],ignore_index=True).sort_values(['t','rv','s','mode'],ascending=[True,False,True,True])
def select(g):
 return g.loc[picks(g,2,.012,.4)].reset_index(drop=True)
def evaluate(z,n=30):
 a,v=paths(z);b,w=paths(z,1)
 out=[]
 for label,arr,vol,delay in [('net',a,v,0),('late',b,w,1)]:
  r=replay(z,arr,vol,('fixed',1.6,1.2,n),delay)
  alt=replay(z,arr,vol,('fixed',1.6,1,n),delay)
  r.loc[z['mode']=='reclaim']=alt.loc[z['mode']=='reclaim']
  if not delay:
   out=pd.concat([z[['time','m','s','mode','shock','rv','wick','flow']],r],axis=1)
  else:out['late']=r.usd
 return out
def report(g):
 rows=[]
 for name,w in [('impulse',g[g['mode']=='impulse']),('reclaim',g[g['mode']=='reclaim']),('both',g)]:
  z=select(w)
  for n in [5,10,15,30]:
   a=evaluate(z,n)
   for segment,v in [('fit',a[a.m<=8]),('test',a[a.m>8]),('all',a)]:
    rows.append([name,n,segment,*score(v.usd),v.late.sum(),v.minutes.median(),v.time.dt.date.nunique()])
   if n==30 and name=='both':a.to_csv(ROOT/'tempo_trades.csv',index=False,float_format='%.9g')
 r=pd.DataFrame(rows,columns=['rule','max','period',*cols,'late','median','days'])
 print(r[(r['max']==30)|(r.rule=='both')].round(3).to_string(index=False))
 r.to_csv(ROOT/'tempo_report.csv',index=False,float_format='%.5f')
if __name__=='__main__':
 x=inputs()
 report(branch(x,wait(x)))

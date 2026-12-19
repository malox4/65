"""Paper test. No orders or private discussion records."""
from .guard_exit import *
from .rare_select import load
def trend(a,tf):
 _,h,l,c,*_=a.reshape(7,-1,tf)
 h=h.max(1);l=l.min(1);c=c[:,-1]
 tr=np.maximum(h,lag(c))-np.minimum(l,lag(c));tr[0]=h[0]-l[0]
 atr=tr[:14].mean();up=down=None;side=-1;z=np.zeros(len(c))
 for i in range(13,len(c)):
  if i>13:atr+=(tr[i]-atr)/14
  mid=(h[i]+l[i])/2;u=mid+2.5*atr;d=mid-2.5*atr
  up=u if up is None or c[i-1]>up else min(up,u)
  down=d if down is None or c[i-1]<down else max(down,d)
  if side==-1 and c[i]>up:side=1
  elif side==1 and c[i]<down:side=-1
  z[i]=side
 return z
def enrich(job):
 m,s,j=job;a=bars(m,s)
 return np.array([trend(a,n)[(j-1)//n-1] for n in [5,15]])
def make():
 x=load(range(1,12))
 x=x[(x.rule=='ema')&(x.wick>=.4)&(x.rv>=3)&(x.shock>=.02)&~x.s.isin(['XAU','XAG'])].reset_index(drop=True).copy()
 x['m']=x.month;x['j']=x.i+2;x['left']=pd.to_datetime(x.t,unit='m').dt.days_in_month*1440-x.j
 groups=x.groupby(['m','s']).indices
 st=np.zeros((len(x),2))
 with ProcessPoolExecutor(4) as pool:
  for ii,r in zip(groups.values(),pool.map(enrich,[(m,s,x.j.values[ii]) for (m,s),ii in groups.items()])):st[ii]=r.T
 x['m5'],x['m15']=st.T
 return x
def select(x,filter_type,block,window):
 free=0;last={};ids=[];blocked=0
 for b in x.iterrows():
  i,row=b
  if row.d<0 or row.t<free:continue
  if filter_type=='both' and min(row.m5,row.m15)<1:continue
  if filter_type=='five' and row.m5<1:continue
  if filter_type=='fifteen' and row.m15<1:continue
  t,p=last.get(row.s,(-1e10,1))
  if block and row.t-t<1440 and abs(row['last']/p-1)<=.01:
   blocked+=1;continue
  ids.append(i);free=row.t+window;last[row.s]=row.t,row['last']
 return x.loc[ids].reset_index(drop=True),blocked
def perf(p):
 eq=np.r_[100,100*np.cumprod(1+p.to_numpy()*.0004)]
 return [eq[-1],100*max(1-eq/np.maximum.accumulate(eq))]
def run():
 x=make();rows=[]
 for slot in (True,False):
  z=x.loc[~((x.t+300)//720).duplicated()] if slot else x
  for filt in ['none','five','fifteen','both']:
   for block in [False,True]:
    y,k=select(z,filt,block,61 if slot else 31)
    a,v=paths(y);b,w=paths(y,1)
    cfg=('fixed',1.6,1.2,30)
    r=replay(y,a,v,cfg);q=replay(y,b,w,cfg,1)
    if slot and filt=='none' and not block:
     assert np.allclose(r.usd,pd.read_csv(ROOT/'tempo_12h.csv').usd)
    rows.append([slot,filt,block,k,len(y),sum(r.usd>0),*perf(r.usd),perf(q.usd-1.2)[0],perf(r.usd[y.m>8])[0],sum(y.m>8)])
    if slot and filt=='both' and block:
     pd.concat([y[['time','s','m5','m15']],r],axis=1).to_csv(ROOT/'level_trades.csv',index=False)
 report=pd.DataFrame(rows,columns='slots trend repeat_guard skipped trades wins end_balance dd_pct stress_balance sep_nov_balance sep_nov_n'.split())
 print(report.round(2).to_string(index=False))
 report.to_csv(ROOT/'level_results.csv',index=False,float_format='%.4f')
if __name__=='__main__':run()

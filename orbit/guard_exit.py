"""Paper execution on minute paths. All feature inputs end before the waiting minute."""
from .guard_bars import *
def paths(x,delay=0):
 n=len(x);a=np.zeros((5,n,120));v=np.zeros((3,n))
 for (m,s),idx in x.groupby(['m','s']).indices.items():
  u=bars(m,s);j=x.j.values[idx].astype(int)
  a[:,idx,:]=u[[0,1,2,3,6]][:,np.minimum(j[:,None]+delay+np.arange(120),u.shape[1]-1)]
  for k,i in zip(idx,j):
   h,l,c=u[1:4,i-62:i-1]
   v[:,k]=[(np.maximum(h[1:],c[:-1])-np.minimum(l[1:],c[:-1])).mean(),l[-5:].min(),h[-5:].max()]
 return a,v
def configs():
 return [('fixed',s,p,n) for s,p in [(1.6,1.2),(.8,.8),(1.2,1.2),(1.2,1.8),(2,1.2),(2,2),(2.8,1.2),(1.6,1),(1.6,1.1),(1,1.2)] for n in [15,60,120]]+[(k,s,p,n) for k,s in [('atr',2),('atr',3),('pivot',.25),('be',1.6),('trail',1.6),('partial',1.6),('stall',1.6)] for p in [.75,1,1.5] for n in [60,120]]
def replay(x,a,v,cfg,delay=0):
 mode,s,tp,n=cfg
 o,h,l,c,f=a[:,:,:n];p=o[:,0];d=x.d.to_numpy()
 unit=v[0]/p
 stop=np.full(len(x),s/100)
 if mode=='atr':stop=np.clip(s*unit,.005,.02)
 if mode=='pivot':stop=np.clip(d*(1-np.where(d>0,v[1],v[2])/p)+s*unit,.005,.02)
 target=np.full(len(x),tp/100) if mode=='fixed' else stop*tp
 end=np.minimum.reduce([np.full(len(x),n),1440-(x.t.values+300+delay)%1440,x.left.values-delay])
 assert (end>=1).all()
 out=p.copy();reason=np.full(len(x),'time',dtype='<U10');minutes=np.zeros(len(x),int)
 active=np.ones(len(x),bool);sl=-stop.copy();carry=np.zeros(len(x));peak=np.zeros(len(x));part=np.zeros(len(x),bool);pnl=np.zeros(len(x))
 for i in range(n):
  z=np.flatnonzero(active)
  if not len(z):break
  if i:carry[z]+=f[z,i]
  side=d[z];price=p[z]
  up=side*(np.where(side>0,h[z,i],l[z,i])/price-1)
  down=side*(np.where(side>0,l[z,i],h[z,i])/price-1)
  loss=down<=sl[z]+1e-12;win=(up>=target[z]-1e-12)&~loss
  peak[z]=np.maximum(peak[z],up)
  stale=(mode=='stall')&(i==9)&(peak[z]<.004)&(side*(c[z,i]/price-1)<0)
  ret=np.where(loss,np.minimum(sl[z],side*(o[z,i]/price-1)),np.where(win,target[z],side*(c[z,i]/price-1)))
  hit=loss|win|stale|(i+1>=end[z])
  reason[z]=np.select([loss,win,stale],['stop','target','stall'],default='time')
  if mode=='partial':
   first=z[(~part[z])&(~loss)&(up>=.5*target[z])]
   pnl[first]=.5*(1000*(.5*target[first]-d[first]*carry[first])-.6*(2+d[first]*.5*target[first]))
   part[first]=True
  if mode=='be':sl[z]=np.where(peak[z]>=.008,.0013,sl[z])
  if mode=='trail':sl[z]=np.maximum(sl[z],peak[z]-.01)
  minutes[z]=i+1;out[z]=ret
  active[z[hit]]=False
 pnl+=(1-.5*part)*(1000*(out-d*carry)-.6*(2+d*out))
 return pd.DataFrame(dict(usd=pnl,exit=reason,minutes=minutes,price=p,stop=p*(1-d*stop),target=p*(1+d*target),risk=stop))
def original():
 x=pd.read_csv(ROOT/'rare_long.csv',parse_dates=['time'])
 x['t']=x.time.astype('datetime64[ns]').astype('int64')//60000000000-300
 x['m']=x.time.dt.month
 x['j']=x.t-x.m.map(lambda m:int(pd.Timestamp(2026,m,1).timestamp()/60))
 x['left']=x.time.dt.days_in_month*1440-x.j;x['d']=1
 return x
def audit():
 x=original();a,v=paths(x);r=replay(x,a,v,configs()[1])
 assert np.allclose(r.usd,x.usd,atol=.0001)
 rows=[]
 for i,b in x.iterrows():
  o,h,l,c,_=a[:,i];p=o[0];k=int(r.minutes[i]);j=b.j
  def first(test):
   hits=np.flatnonzero(test);return int(hits[0]+1) if len(hits) else 0
  hit=first(h>=p*1.012);after=first((np.arange(120)>=k)&(h>=p*1.012))
  event=first(l<=p*.984)
  before=100*(max(h[:k-1],default=p)/p-1)
  low=100*(min(l[:60])/p-1)
  btc=bars(b.m,'BTC')[3];br=100*(btc[j+k-1]/btc[j-1]-1)
  low_to=100*(min(l[:hit])/p-1) if hit else np.nan
  rows.append([b.time,b.s,p,r.exit[i],k,r.usd[i],before,100*(l[:k].min()/p-1),low,after,low_to,br,100*(p/v[1,i]-1),100*v[0,i]/p,100*(c[59]/p-1)])
 z=pd.DataFrame(rows,columns='time symbol entry exit minute usd peak_before_exit_pct low_through_exit_pct low60_pct later_goal_min low_to_first_goal_pct btc_to_exit_pct above_prior_low_pct atr60_pct close60_pct'.split())
 z.to_csv(ROOT/'guard_audit.csv',index=False,float_format='%.8g')
 print(z[z.usd<0].round(2).to_string(index=False))
if __name__=='__main__':audit()

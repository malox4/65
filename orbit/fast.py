"""Historical paper replay. Run fast_dec first."""
from .sweep_dec import *
import pickle
def historical(s):
 z=np.load(DIR/f'perp_{s}.npz')
 o,h,l,c,q=z['bars']
 with np.load(DIR/f'lab_{s}.npz') as data: signals={k:data[k] for k in names}
 H=h.reshape(-1,15).max(1);L=l.reshape(-1,15).min(1);C=c[14::15];Q=q.reshape(-1,15).sum(1)
 prev=lag(C);prev[0]=C[0]
 tr=np.maximum(H,prev)-np.minimum(L,prev)
 tr[13]=tr[:14].mean()
 A=np.r_[[np.nan]*13,pd.Series(tr[13:]).ewm(alpha=1/14,adjust=False).mean().values]
 quiet=(abs(C/lag(C,4)-1)<.03)&(abs(C/prev-1)<.015)&(abs(C/lag(C,96)-1)<.10)&(roll(H,4,'max')/roll(L,4,'min')<1.04)&(Q<5*lag(roll(Q,20)))
 safe=(Q>=50000)&(roll(Q,96,'sum')>=1e7)
 for t,_ in calendar:
  diff=np.arange(15,len(c)+1,15)-(t-T[0])//60
  safe&=~((diff>=-91)&(diff<60))
 free=0;rows=[]
 for i,d,p,stop in sorted(sweep(H,L,C,A)):
  m=(i+1)*15
  if m<8640 or m<free or not safe[i] or m+62>=len(c) or (m+300)%1440>=1379:continue
  end=min(m+900,m+1379-(m+300)%1440,len(c)-62)
  free=end
  hit=np.flatnonzero(l[m+1:end]<=p if d>0 else h[m+1:end]>=p)
  if not len(hit):continue
  start=m+1+hit[0];j=start//15-1
  if not safe[j] or (o[start]-stop)*d<=0 or q[start-1]==0:continue
  free=start+60
  votes=[k for k in names if signals[k][j]==d]
  if len(votes)<2 or start%15==0:continue
  rows.append((s,start,d,p,stop,A[j],bool(quiet[i] and quiet[j]),votes,z['bars'][:4,start:start+60].copy(),z['ft'],z['rate'],m))
 return rows
def replay(row,month):
 s,t,d,p,stop,atr,quiet,votes,bars,ft,rates,m=row
 o,h,l,c=bars
 assert (p-stop)*d>0 and len(c)==60 and t>m
 base_time=pd.Timestamp(2026,month,1,5)
 entry=base_time+pd.Timedelta(minutes=int(t))
 record=dict(symbol=s,entry=entry,confirmed=entry.floor('15min'),setup=base_time+pd.Timedelta(minutes=int(m)),side=d,price=p,zone_stop=stop,atr=atr,signals='+'.join(votes),volatile=not quiet,span=100*(max(h)/min(l)-1))
 risk0=d*(p-stop)
 up,down=(h,l) if d==1 else (l,h)
 carry=np.cumsum([0.]+[rates[ft==t+k].sum() for k in range(1,60)])
 for name,risk in [('zone',risk0),('tight',.7*risk0),('wide',1.4*risk0),('atr1',atr),('atr15',1.5*atr),('atr2',2*atr)]:
  for mode in ['1','1.5','2','3','4','partial','trail','time','be']:
   sl=p-d*risk
   target=p+d*risk*(float(mode) if mode[0].isdigit() else 3)
   weight=1.;profit=0
   for k in range(60):
    def net(out):return 10000*d*(out/p-1-carry[k])-6*(1+out/p)
    if d*(down[k]-sl)<=0:
     out=min(o[k],sl) if d>0 else max(o[k],sl)
     break
    out=c[k]
    if k==0:continue
    if mode not in ('trail','time') and d*(up[k]-target)>=0:
     if mode=='partial' and weight==1:
      profit+=.5*net(p+d*risk);weight=.5
     out=target;break
    if mode in ('partial','trail','be') and d*(up[k]-p)>=risk:
     if mode=='partial' and weight==1:
      profit+=.5*net(p+d*risk);weight=.5
     new=up[k]-d*atr if mode=='trail' else p
     if d*(new-sl)>0:sl=new
   record[name+'_'+mode]=profit+weight*net(out)
 return record
if __name__=='__main__':
 with ProcessPoolExecutor(6) as pool:rows=sum(pool.map(historical,PAIRS.dropna().index),[])
 with open(base/'fast.pkl','rb') as f:dec=pickle.load(f)
 x=pd.DataFrame([replay(r,8) for r in rows]+[replay(r,12) for r in dec]).sort_values('entry')
 assert not x.duplicated(['symbol','entry']).any()
 cols=x.columns[11:]
 x.to_csv(DIR/'fast_full.csv',index=False)
 results=[]
 for col in cols:
  rec={'variant':col}
  for name,g in [('fit',x[x.entry.dt.month<10]),('octnov',x[x.entry.dt.month.isin([10,11])]),('dec',x[x.entry.dt.month==12]),('all',x),('fast',x[x.volatile])]:
   r=g[col]/10
   equity=np.r_[0,r.cumsum()]
   for k,v in dict(n=len(r),usd=r.sum(),win=100*(r>0).mean(),dd=max(np.maximum.accumulate(equity)-equity),pf=r[r>0].sum()/-r[r<0].sum()).items():rec[name+'_'+k]=v
  results.append(rec)
 grid=pd.DataFrame(results).sort_values('fit_usd',ascending=False)
 grid.to_csv(ROOT/'fast_grid.csv',index=False,float_format='%.5f')
 pick=grid.iloc[0].variant
 x[[*x.columns[:11],'zone_2',pick,'atr1_be']].to_csv(ROOT/'fast_trades.csv',index=False,float_format='%.10g')
 print(grid.set_index('variant')[['fit_usd','octnov_usd','dec_usd','all_usd','all_dd','fast_usd']].loc[list(grid.variant[:5])+['zone_2']])

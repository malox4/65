"""Research only. Local times UTC+5. python -m orbit.news_mix"""
import pandas as pd,numpy as np
from pathlib import Path
root=Path(__file__).parent
base=pd.Timestamp('2026-08-01 05:00')
news=pd.read_csv(root/'fast_events.csv',parse_dates=['local_time'])
macro=pd.read_csv(root/'lab_news.csv',parse_dates=['utc']).query('minutes==15')
events=sorted(set((news.local_time.dt.ceil('min')-base).dt.total_seconds().astype(int)//60))
macro=sorted(set((macro.utc+pd.Timedelta(hours=5)-base).dt.total_seconds().astype(int)//60))
def clean(ts):
 keep=[]
 for t in ts:
  if t>=10080 and t+66<122*1440 and (not keep or t-keep[-1]>=66):keep.append(t)
 return keep
events=clean(events);macro=clean(macro)
pairs=pd.read_csv(root/'lab_pairs.csv').dropna().symbol
names='tape order_block ob_inside ultra choch trend_pullback vwap_reclaim matic DR liq_ob'.split()
def run():
 rows=[]; reactions=[]
 for s in pairs:
  with np.load(f'top/perp_{s}.npz') as z:
   o,h,l,c,v=z['bars'];ft=z['ft'];rate=z['rate']
  with np.load(f'top/lab_{s}.npz') as z:
   votes=np.stack([z[k] for k in names]);families=z['families_2']
  for source,ts in [('exchange',events),('macro',macro)]:
   for t in ts:
    when=base+pd.Timedelta(minutes=t)
    ret=lambda m,n:100*(o[m+n]/o[m]-1)
    reactions.append([source,s,when,ret(t-15,15),ret(t,15),ret(t,60),ret(t-10080,15),ret(t-10080,60)])
    m=t+5
    if (m+300)%1440>1380:continue
    j=m//15-1
    if v[m-1440:m].sum()<1e7 or v[m-5:m].sum()<50000:continue
    move=o[m]/o[t]-1
    if abs(move)<.003:continue
    d=np.sign(move)
    vol=v[t:m].sum()/max(v[t-60:t].sum()/12,1)
    a=b=np.nan
    hi=h[(j-13)*15:(j+1)*15].reshape(-1,15).max(1)
    lo=l[(j-13)*15:(j+1)*15].reshape(-1,15).min(1)
    prev=c[(j-13)*15-1:(j+1)*15-1:15]
    atr=(np.maximum(hi,prev)-np.minimum(lo,prev)).mean()
    p=o[m]
    for side in [d,-d]:
     n=(votes[:,j]==side).sum()
     for rr in [1,2,3]:
      stop=p-side*atr;target=p+side*rr*atr
      for k in range(m,m+60):
       if (l[k]<=stop if side>0 else h[k]>=stop):out=min(o[k],stop) if side>0 else max(o[k],stop);break
       if (h[k]>=target if side>0 else l[k]<=target):out=target;break
       out=c[k]
      pnl=1000*side*(out/p-1-rate[(ft>m)&(ft<=k)].sum())-.6*(1+out/p)
      rows.append([source,when,s,'follow' if side==d else 'fade',side,n,vol,families[j]==side,rr,p,stop,target,pnl])
 x=pd.DataFrame(rows,columns='source time symbol mode side votes volume family rr entry stop target usd'.split())
 x.to_csv('top/news_candidates.csv',index=False)
 r=pd.DataFrame(reactions,columns='source symbol time pre post15 post60 ref15 ref60'.split())
 r['group']=np.where(r.symbol=='BTC','BTC','alts')
 for k in ['pre','post15','post60','ref15','ref60']:r[k]=r[k].abs()
 print(r.groupby(['source','group']).mean(numeric_only=True))
 r.groupby(['source','group','time']).mean(numeric_only=True).to_csv(root/'news_reaction.csv')
 report=[]
 for (src,mode,rr),g in x.groupby(['source','mode','rr']):
  for filt,mask in [('all',g.votes>=0),('one',g.votes>=1),('two',g.votes>=2),('volume',g.volume>=2),('both',(g.volume>=2)&(g.votes>=1)),('family',g.family)]:
   # At most one position per news, largest relative volume, alphabetical tie break.
   a=g[mask].sort_values(['time','volume','symbol'],ascending=[True,False,True]).drop_duplicates('time')
   rec=[src,mode,rr,filt]
   for q in [a[a.time<'2026-10-01'],a[a.time>='2026-10-01'],a]:
    u=q.usd;rec.extend([len(q),u.sum(),(u>0).mean()*100,u.sum()-u.groupby(q.time.dt.date).sum().max(),u.sum()-1.2*len(u)])
   report.append(rec)
 z=pd.DataFrame(report,columns=['source','mode','rr','filter']+[x+'_'+y for x in ['fit','test','all'] for y in ['n','usd','win','exday','stress']])
 z.to_csv(root/'news_grid.csv',index=False,float_format='%.5f')
 print(len(events),len(macro))
 print(z.query('fit_n>=20 and test_n>=20').nlargest(5,'fit_usd').round(2).to_string(index=False))
if __name__=='__main__':run()

from .basket import *
def stats(ts,pnl,syms,cost):
 if not len(ts):return [0,0,0,0,0,0,0,0]
 eq=np.r_[0,pnl.cumsum()]
 daily=np.bincount((ts+18000)//86400-(ts[0]+18000)//86400,weights=pnl)
 return [len(ts),len(np.unique(syms)),(pnl>0).mean()*100,pnl.sum(),pnl.sum()-daily.max(),pnl.sum()-len(ts)*cost,(np.maximum.accumulate(eq)-eq).max(),pnl.min()]
def score(venue):
 ss=[venue] if venue.startswith('X') else sorted(coins.symbol)
 names={};report=[];size=14000
 best=np.zeros(900*size,np.float32)
 syms=np.zeros(len(best),np.int16);pnl=np.zeros(len(best))
 count=0
 for i,s in enumerate(ss):
  x=pd.read_pickle(cache/f'{s}.pkl')
  x=x[x.venue==venue]
  if x.empty:continue
  count+=1
  ids=x.rule.map({k:names.setdefault(k,len(names)) for k in x.rule.unique()}).values
  idx=ids*size+(x.time.values-stamp(8))//900
  vol=x.volume.values
  valid=vol>best[idx];w=idx[valid]
  best[w]=vol[valid];syms[w]=i;pnl[w]=x.usd.values[valid]
 print(venue,count,len(names),flush=True)
 for key,num in names.items():
  offset=num*size
  idx=np.flatnonzero(best[offset:offset+size])
  keep=[];free=0
  for j in idx:
   if j>=free:keep.append(j);free=j+4
  ii=np.array(keep,dtype=int)
  t=stamp(8)+ii*900
  r=pnl[offset+ii];s=syms[offset+ii];cost=2.4 if venue=='spot' else 1.2
  row=[venue,key]
  for lo,hi in [(8,10),(10,12),(12,13),(8,13)]:
   ok=(t+18000>=stamp(lo))&(t+18000<(stamp(hi) if hi<=12 else stamp(12,18)))
   row+=stats(t[ok],r[ok],s[ok],cost)
  report.append(row)
 cols=['venue','rule']+[a+'_'+b for a in ['fit','test','dec','total'] for b in 'n coins win usd exday stress dd worst'.split()]
 df=pd.DataFrame(report,columns=cols)
 df['score']=(df.fit_stress+df.fit_exday-df.fit_dd)/np.maximum(df.fit_n,1)**.5
 return df
if __name__=='__main__':
 with ProcessPoolExecutor(3) as pool:z=pd.concat(pool.map(score,['XAU','XAG','spot','perp']))
 z.to_csv('top/basket_all.csv',index=False,float_format='%.6f')
 for venue,g in z.groupby('venue'):
  minN=30 if venue.startswith('X') else 100
  f=g[g.fit_n>=minN]
  print(venue,len(f),'positive',len(f[(f.fit_usd>0)&(f.test_usd>0)]))
  print(pd.concat([f.nlargest(2,'score'),f.nlargest(2,'total_usd')])[['rule','fit_n','fit_usd','test_n','test_usd','dec_n','dec_usd','total_usd','total_stress','total_exday','total_dd']].round(2).to_string(index=False))

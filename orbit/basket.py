"""M15 paper research. Run after basket_data. No broker or account connection."""
from .basket_data import cache
from .flow import sweep,coins,ROOT,calendar,stamp,roll,ema,lag,pd,np,ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
bases='trend_pullback order_block sweep_fvg squeeze bos_retest choch range_retest volume_reversal vwap_reclaim rsi_divergence brake DR tape matic ob_inside buy_sell_v1 liq_ob sessions_margin ultra double head_shoulders flag btc_divergence old_OB old_CHoCH beta_lag residual_revert flow_break absorption failed_break engulf pinbar bb_return rsi_exit donchian triangle momentum_1h trend_flow repo_3_bars3 ten_3_bars3 families_2 families_3'.split()
events=pd.read_csv(ROOT/'fast_events.csv',parse_dates=['local_time'])
macro=np.array([t for t,_ in calendar]+[stamp(12,d)+(1140 if d==9 else 810)*60 for d in [4,9,10,15]])
alerts=pd.read_csv('top/alerts.csv',parse_dates=['entry'])
def utc(series):return series.astype('datetime64[ns]').astype('int64').values//10**9-18000
def recent(t,e,n):
 e=np.sort(e)
 if not len(e):return np.zeros(len(t),bool)
 i=np.searchsorted(e,t-60,'right')-1
 return (i>=0)&(t-e[i]<=n*60)
@lru_cache(None)
def market(s):
 a=np.load(cache/f'{s}.npz')['a']
 return a[:,4]
def process(s):
 z=np.load(cache/f'{s}.npz')
 a=z['a'];t,o,h,l,c,v,q=a.T;t=t.astype('int64')+900
 A=z['atr']*c;dv=z['delta'];rv=q/np.maximum(1,lag(roll(q,20)))
 rules={k:z[k] for k in bases}
 trend=np.sign(ema(c,20)-ema(c,50))
 rules['EMA2050']=np.where(trend!=lag(trend),trend,0)
 sw=np.zeros(len(c))
 for i,d,p,stop in sweep(h,l,c,A):
  if np.isfinite(p):sw[i]=d
 rules['SweepBOS']=sw
 mean=roll(c,20);sd=roll(c,20,'std')
 rules['orbit_momentum']=np.where(abs(c-mean)>.45*sd,np.sign(c-mean),0)
 rules['orbit_revert']=np.where(abs(c-mean)>sd,-np.sign(c-mean),0)
 rules['orbit_breakout']=np.where(c>lag(roll(c,16,'max')),1,np.where(c<lag(roll(c,16,'min')),-1,0))
 rules['orbit_volatility']=np.where(abs(c-lag(c))>sd,np.sign(c-lag(c)),0)
 rules['volume_shock']=np.where((rv>2)&(abs(dv)>.2),np.sign(dv),0)
 rules['relative_reversal']=-rules['volume_shock']
 btc=market('BTC')[:len(c)]
 b=np.sign(btc-lag(btc,4))
 gold=market('XAU')[:len(c)]
 g=np.sign(gold-lag(gold,4))
 g=np.pad(g,(0,len(c)-len(g)))
 e=recent(t,utc(events.local_time),60)
 mac=recent(t,macro,90)
 f=alerts[alerts.symbol==s]
 alert=recent(t,utc(f[f.side==1].entry),60).astype(int)-recent(t,utc(f[f.side==-1].entry),60).astype(int)
 flow=np.where(abs(dv)>.10,np.sign(dv),0)
 dirs={'trend':trend,'counter':-trend,'btc':b,'btcOpp':-b,'delta':flow,'absorb':-flow,'gold':g,'goldOpp':-g,'alert':alert,'alertOpp':-alert}
 masks={'volume':rv>=1.5,'news':e,'macro':mac,'quiet':~(mac|e),'US':((t%86400)>=13*3600)&((t%86400)<20*3600),'asia':t%86400<8*3600}
 valid=(t>=stamp(8,8))&((t+18000)%86400<=22*3600+45*60)&(t<stamp(12,18)-18000-4500)&(q>10000)&(roll(q,96,'sum')>=1e6)&(A>0)
 valid[-5:]=False
 if s in ['XAU','XAG']:dirs.pop('alert');dirs.pop('alertOpp')
 if s=='XAU':dirs.pop('gold');dirs.pop('goldOpp')
 if s=='BTC':dirs.pop('btc');dirs.pop('btcOpp')
 out=[]
 for venue,arr in [('spot',a),('perp',z['bars'])]:
  if not len(arr) or (venue=='spot' and s in ['XAU','XAG']):continue
  if s in ('XAU','XAG'):venue=s
  O,H,L,C=arr[:,1:5].T
  ft=z['ft'];rates=z['r']
  carry=np.zeros(len(t))
  if venue!='spot':
   idx=np.searchsorted(arr[:,0],ft//60*60,side='right')-1
   np.add.at(carry,idx,rates)
  for d in ([1] if venue=='spot' else [1,-1]):
   # Signal on closed bar i. Wait a full M15 bar and enter at i+2.
   p=np.roll(O,-2);risk=1.5*A/c*p
   stop=p-d*risk;target=p+2*d*risk
   done=np.zeros(len(c),bool);fund=np.zeros(len(c));length=np.zeros(len(c),int)
   for k in range(2,6):
    op,hi,lo,cl=[np.roll(y,-k) for y in [O,H,L,C]]
    if k>2:fund+=np.where(done,0,np.roll(carry,-k))
    sl=lo<=stop if d==1 else hi>=stop
    tp=hi>=target if d==1 else lo<=target
    val=np.where(sl,np.minimum(op,stop) if d==1 else np.maximum(op,stop),np.where(tp,target,cl))
    outprice=np.where(done,outprice if k>2 else val,val)
    length[~done]=k-1;done|=sl|tp
   cost=1.2 if venue=='spot' else .6
   pnl=1000*d*(outprice/p-1-fund)-cost*(1+outprice/p)
   flags={**masks,**{name:y==d for name,y in dirs.items()}}
   for name,x in rules.items():
    I=np.flatnonzero(valid&(x==d))
    if not len(I):continue
    for key,y in flags.items():
     J=I[y[I]]
     if not len(J):continue
     out.append(pd.DataFrame(dict(venue=venue,rule=name+'+'+key,symbol=s,time=t[J]+900,side=d,volume=rv[J],price=p[J],stop=stop[J],target=target[J],usd=pnl[J],bars=length[J])))
 df=pd.concat(out,ignore_index=True)
 df.to_pickle(cache/f'{s}.pkl')
 return s,len(df)
if __name__=='__main__':
 with ProcessPoolExecutor(5) as pool:
  for item in pool.map(process,['XAU','XAG']+coins.symbol.tolist()):print(item,flush=True)

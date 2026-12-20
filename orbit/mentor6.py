"""Independent mentor-channel hypothesis pilot; paper only. Old modules read, never modified."""
import json,heapq
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import numpy as np,pandas as pd
from orbit.multitf65 import aggregate,arr,closed_values,trend,buildlib,getlib,metrics
from orbit.stopshadow65 import load_minute,followup,portfolio,COST
from orbit.repo50_channels import fifty,native_series,ema,roll,lag
from orbit.repo50_individual import outcomes
P=Path('orbit/mentor6'); TF=(1,5,15,30,60,240)
SPLITS=['2026-08-03','2026-10-01','2026-11-01','2026-12-01','2026-12-19']
def load(c):
 x=load_minute(c,['2026-08','2026-09','2026-10','2026-11'],'minute')
 tail=[pd.read_csv(f'minute_daily/{c}USDT-1m-2026-12-{i:02d}.zip',header=0,usecols=[0,1,2,3,4,5,7,10]) for i in range(1,19)]
 for d in tail:d.columns=[0,1,2,3,4,5,7,10];d.index=pd.to_datetime(d[0],unit='ms',utc=True)
 x=pd.concat([x]+tail).astype(float)
 assert (np.diff(x.index.asi8)==60*10**9).all()
 return x
def rules(x,frames,tf):
 o,h,l,c,v,q,buy=x[[1,2,3,4,5,7,10]].values.T
 a=roll(np.maximum(h-l,np.maximum(abs(h-lag(c)),abs(l-lag(c)))),14)
 t=x.index+pd.Timedelta(minutes=tf)
 higher=next((k for k in TF if k>tf),None)
 ht=closed_values(t,frames[higher].index,trend(frames[higher]),higher) if higher else trend(x)
 delta=2*buy/np.maximum(q,1e-12)-1
 out={}
 def recent(x,n):return roll(x.astype(float),n,'max')==1
 for d in (1,-1):
  C=d*c;O=d*o;H=h if d==1 else -l;L=l if d==1 else -h
  high=lag(roll(H,20,'max'));low=lag(roll(L,20,'min'))
  bull=C>O;sr=L<low;sw=sr&(C>low);br=C>high;minor=C>lag(roll(H,3,'max'))
  level=pd.Series(np.where(br,high,np.nan)).ffill(limit=10).values
  bounce=(L<=level+.15*a)&(C>level)&bull
  gap=L>lag(H,2);glo=pd.Series(np.where(gap,lag(H,2),np.nan)).ffill(limit=12).values
  ghi=pd.Series(np.where(gap,L,np.nan)).ffill(limit=12).values
  fvg=(L<=ghi)&(L>=glo-.25*a)&(C>ghi)&bull&~gap
  ob_event=(lag(C)<lag(O))&(C-O>1.1*a)&minor
  ob_top=pd.Series(np.where(ob_event,lag(H),np.nan)).ffill(limit=15).values
  ob_bottom=pd.Series(np.where(ob_event,lag(L),np.nan)).ffill(limit=15).values
  ob=(L<=ob_top)&(L>=ob_bottom-.1*a)&(C>ob_top)&bull&~ob_event
  r=(C-low)/np.maximum(high-low,1e-15)
  vol=q/np.maximum(lag(roll(q,20)),1)
  wick=(np.minimum(O,C)-L)/np.maximum(H-L,1e-15)
  # PO3 proxy: compression preceding sweep, then break in opposite direction.
  compression=lag(roll(H,12,'max')-roll(L,12,'min'))<4*a
  # Equal low proxy: at least two near-extreme lows on distinct earlier bars.
  equal=recent(abs(lag(L)-low)<.15*a,10)&(abs(lag(L,2)-low)<.3*a)
  def add(k,m):
   out.setdefault(k,np.zeros(len(c),np.int8))[m]=d
  add('zvezdin_retest',bounce&(ht==d)&(vol>1.2)&(lag(a)<lag(a,5)))
  add('zvezdin_false_break',sw&bull&(vol>1.3)&(wick>.3))
  add('sm_poi', (fvg|ob)&(ht==d)&minor)
  add('sm_sweep_confirm',recent(sw,8)&minor&(ht==d)&(C-O>.5*a))
  add('sm_ote', (r>=.21)&(r<=.38)&(ht==d)&(fvg|ob))
  add('brooks_ob_liquidity',ob&recent(sw,20)&(ht==d))
  add('brooks_flow_proxy',recent(sw,5)&minor&(d*delta>.15)&(vol>1.2))
  add('crypto_po3',recent(sw&compression,6)&minor&(C-O>.7*a))
  add('smoke_price_action_proxy',sw&bull&(wick>.45)&(vol>1.2))
  add('smart_fake_bos',recent(sw&equal,6)&minor&(ht==d))
  # Asian range 00:00–06:00 UTC, fixed convention chosen for reproducibility.
  day=x.index.floor('D');asia=x.index.hour<6;post=(x.index.hour>=6)&(x.index.hour<16)
  al=pd.Series(np.where(asia,L,np.nan)).groupby(day).cummin().groupby(day).ffill().values
  sweep_asia=post&(L<al)&(C>al)
  add('brooks_asia_sweep',post&recent(sweep_asia,6)&minor)
  first_break=recent((lag(C)<lag(low))&(C<low),12)
  add('smart_double_trap',first_break&recent(sw,8)&minor)
 return out,a
def main_coin(c):
 _,lib=getlib();x=load(c);b=load('BTC');frames={k:aggregate(x,1,k) for k in TF};btc={k:aggregate(b,1,k) for k in TF}
 ctx=(native_series(arr(frames[60]),60),native_series(arr(frames[240]),240),native_series(arr(btc[60]),60))
 o,h,l=x[[1,2,3]].values.T;cuts=[x.index.searchsorted(pd.Timestamp(s,tz='UTC')) for s in SPLITS]
 records=[];events=[]
 tick=float(pd.read_csv('orbit/universe100.csv').set_index('symbol').tick.get(c,1e-8))
 for tf in TF:
  z=frames[tf];r,a=rules(z,frames,tf)
  delta=2*z[10].values/np.maximum(z[7].values,1)-1
  print('start',c,tf,flush=True)
  old,_=fifty(arr(z),tick,c,arr(btc[tf]),delta,ctx,tf)
  # Prior rules are unmodified; group duplicate families before counting support.
  groups=['trend_pullback ema_cross EMA2050','order_block choch sweep_fvg bos_retest old_OB old_CHoCH SweepBOS','double head_shoulders flag triangle','DR tape matic brake','flow_break absorption trend_flow volume_shock','rsi_exit bb_return failed_break','beta_lag btc_divergence residual_revert']
  used=set(' '.join(groups).split());groups+=[' '.join(k for k in old if k not in used)]
  A=np.full(len(x),np.nan);A[tf-1::tf]=np.maximum(a*1.2,.0056*z[4].values)
  for d in (-1,1):
   en,R,net,sl,tp=outcomes(lib,o,h,l,A,d,1.,2.5)
   def votes(group,d):
    keys=[k for k in group.split() if k in old]
    v=np.any([old[k]==d for k in keys],axis=0)
    return roll(v.astype(float),3,'max')==1
   support=sum(votes(g,d) for g in groups);oppose=sum(votes(g,-d) for g in groups)
   for name,v in r.items():
    for mode,mask in [('solo',v==d),('mix',(v==d)&(support>=2)&(support>oppose))]:
     ids=(np.flatnonzero(mask)+1)*tf;ids=ids[ids<len(x)]
     ids=ids[np.isfinite(sl[ids])&(np.abs(o[ids]-sl[ids])/o[ids]+COST<=.015)]
     rec=dict(coin=c,tf=tf,rule=name,side=d,mode=mode)
     for tag,start,end in zip(('fit','val','nov','dec'),cuts,cuts[1:]):
      free=start;vals=[];pending=0
      for j in ids[(ids>=start)&(ids<end)]:
       if j<free:continue
       if en[j]<0 or en[j]>end:pending=1;break
       vals.append(net[j]*400);free=en[j]
      rec.update({tag+'_n':len(vals),tag+'_w':sum(v>0 for v in vals),tag+'_pnl':sum(vals),tag+'_open':pending})
     records.append(rec)
     if rec['fit_n']>=30 and rec['val_n']>=10 and rec['fit_pnl']>0 and rec['val_pnl']>0:
      quality=min(rec['fit_pnl']/(rec['fit_n']+30),rec['val_pnl']/(rec['val_n']+30))
      for j in ids[ids>=cuts[2]]:
       events.append(dict(coin=c,tf=tf,strategy=name,side=d,mix=mode,t=x.index[j],entry=o[j],stop=sl[j],target=tp[j],quality=quality,end=x.index[en[j]-1]+pd.Timedelta(minutes=1) if en[j]>0 else pd.NaT,net=net[j]*400 if en[j]>0 else np.nan))
  print(c,tf,len(records),len(events),flush=True)
 pd.DataFrame(records).to_csv(P/(c+'_profiles.csv'),index=False);pd.DataFrame(events).to_csv(P/(c+'_events.csv'),index=False)
def main():
 buildlib();coins=pd.read_csv('orbit/stopshadow_universe.csv').query('selected').coin.tolist()
 with ProcessPoolExecutor(6) as pool:list(pool.map(main_coin,coins))
if __name__=='__main__':main()

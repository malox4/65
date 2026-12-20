"""Entry hypotheses adapted from public YouTube transcripts. Offline research only."""
import json
from pathlib import Path
import pandas as pd,numpy as np
from concurrent.futures import ProcessPoolExecutor
from orbit.stopshadow65 import load_minute,aggregate,followup,MONTHS,COST,portfolio
from orbit.multitf65 import buildlib,getlib
from orbit.repo50_individual import outcomes
from orbit.repo50_channels import ema,roll,lag,rsi
P=Path('orbit/video30');P.mkdir(exist_ok=True)
def features(x):
 o,h,l,c,v=x[[1,2,3,4,5]].values.T
 up=c>o;dn=c<o
 def cross(a,b):return (a>b)&(lag(a)<=lag(b) if isinstance(b,np.ndarray) else lag(a)<=b)
 def recent(y,n=5):return roll(y,n,'max')==1
 def hi(n):return lag(roll(h,n,'max'))
 def lo(n):return lag(roll(l,n,'min'))
 a=roll(np.maximum(h-l,np.maximum(abs(h-lag(c)),abs(l-lag(c)))),14)
 E={k:ema(c,k) for k in (5,8,9,12,13,20,21,26,34,50,68,136,200)}
 m=E[12]-E[26];sig=ema(m,9);r=rsi(c,14);f=rsi(c,8)
 ny=x.index.tz_convert('America/New_York');tm=ny.hour*60+ny.minute;day=ny.date
 def bounds(start,end):
  mask=(tm>=start)&(tm<end)
  def b(z,op):return getattr(pd.Series(z).where(mask).groupby(day),op)().groupby(day).ffill().where(tm>=end).values
  return b(h,'cummax'),b(l,'cummin')
 H,L=bounds(570,585);H4,L4=bounds(0,240)
 vw=(pd.Series(v*(h+l+c)/3).groupby(day).cumsum()/pd.Series(v).groupby(day).cumsum()).values
 def st(n,k):
  q=roll(l,n,'min');return roll(100*(c-q)/np.maximum(roll(h,n,'max')-q,1e-15),k)
 K=st(14,3);D=roll(K,3);quad=np.array([st(9,3),K,st(40,10),st(60,10)])
 out={}
 for d in [1,-1]:
  C=d*c;O=d*o;U=h if d==1 else -l;B=l if d==1 else -h
  R=r if d==1 else 100-r;F=f if d==1 else 100-f
  T={k:d*z for k,z in E.items()};V=d*vw
  Y=H if d==1 else -L;Z=L4 if d==1 else -H4
  peak=hi(20) if d==1 else -lo(20);floor=lo(20) if d==1 else -hi(20)
  br=C>peak;sw=(B<floor)&(C>floor);bull=C>O
  engulf=bull&(lag(C)<lag(O))&(C>lag(O))&(O<=lag(C))
  def bounce(z):return (B<=z)&(C>z)&bull
  def add(i,y):
   if i not in out:out[i]=np.zeros(len(c),np.int8)
   out[i][y]=d
  minor=C>lag(roll(U,3,'max'));div=(B<lag(roll(B,10,'min')))&(R>lag(roll(R,10,'min'))+3)
  add(3,(tm<720)&recent(cross(C,Y),8)&bounce(Y))
  add(4,(C>T[200])&cross(d*m,d*sig))
  add(5,(d==1)&(C>T[200])&(R>50)&engulf)
  add(6,(lag(C)<lag(Z))&(C>Z)&(C<(H4 if d==1 else -L4))&(tm>240))
  add(9,recent(sw,8)&(lag(C-O)>lag(a))&(C>lag(U)))
  add(10,br&(lag(roll(B,5,'min'))>lag(roll(B,5,'min'),6)))
  add(11,(lag(C,6)-lag(C,12)>3*a)&(lag(roll(U,6,'max')-roll(B,6,'min'))<2*a)&(C>lag(roll(U,6,'max'))))
  add(28,(T[34]>T[68])&(T[68]>T[136])&(C>T[34])&engulf&(R>52))
  top=ema(U,200);bot=ema(B,200)
  add(29,(lag(C,5)>lag(top,5))&(B>bot)&bounce(top)&(C>lag(U)))
  add(30,recent(cross(T[9],T[20]),20)&(T[9]>T[20])&recent(bounce(T[20]))&minor)
  add(32,cross(T[5],T[8])&(C>T[13])&(C>T[5]))
  add(34,(T[50]>T[200])&bounce(T[50]))
  add(35,bounce(T[50])&engulf)
  add(38,(C>T[50])&(T[9]>T[21])&bounce(T[21]))
  add(41,cross(R,50))
  add(42,recent(R<30,10)&minor)
  add(44,(lag(div,1)==1)&bull)
  add(46,(C>T[50])&(R>=30)&(R<=40)&bull)
  add(49,(R>50)&cross(F,50))
  add(50,cross(R,30))
  add(101,(V>lag(V,5))&(lag(C,5)>lag(V,5))&bounce(V))
  add(102,recent(br,12)&bounce(V))
  add(103,(C>T[9])&(C>V)&cross(C,Y))
  add(104,(d==-1)&cross(C,V)&(O-B>.35*(U-B)))
  add(109,recent(sw,3)&engulf)
  gap=B>lag(U,2)
  add(110,recent(sw,15)&recent(minor,6)&recent(gap,4)&bounce(lag(U,2)))
  add(113,(C>T[200])&recent(sw,15)&recent(gap,6)&minor)
  add(115,recent(sw,4)&(C-O>a)&minor)
  k=K if d==1 else 100-K
  add(127,(C>T[200])&cross(d*K,d*D)&(k<20))
  add(131,recent((quad.max(0)<20 if d==1 else quad.min(0)>80),4)&cross(k,20))
 return out,a
def run(coin):
 _,lib=getlib();ix,data,cut=followup([coin]);x=load_minute(coin,MONTHS[:3],'minute')
 z=pd.DataFrame(data[coin],index=ix,columns=[1,2,3,4])
 tail=[load_minute(coin,['2026-11'],'minute')]+[pd.read_csv(f'minute_daily/{coin}USDT-1m-2026-12-{k:02d}.zip',skiprows=1,header=None,usecols=[0,1,2,3,4,5,7,10]) for k in range(1,19)]
 u=pd.concat(tail,ignore_index=True).astype(float);u.index=pd.to_datetime(u[0],unit='ms',utc=True)
 x=pd.concat([x,u]);assert (np.diff(x.index.asi8)==60000000000).all()
 o,h,l=x[[1,2,3]].values.T;records=[];events=[]
 cuts=[x.index.searchsorted(pd.Timestamp(s,tz='UTC')) for s in ['2026-08-03','2026-10-01','2026-11-01','2026-12-01','2026-12-19']]
 for tf in (1,5,15):
  b=aggregate(x,1,tf);rules,atr=features(b);A=np.full(len(x),np.nan);A[tf-1::tf]=np.maximum(atr*1.2,.0056*b[4].values)
  for d in [-1,1]:
   en,R,net,sl,tp=outcomes(lib,o,h,l,A,d,1.,2.5)
   for i,v in rules.items():
    ids=(np.flatnonzero(v==d)+1)*tf;ids=ids[ids<len(x)]
    ids=ids[np.isfinite(sl[ids])&(np.abs(o[ids]-sl[ids])/o[ids]+COST<=.015)]
    rec=dict(coin=coin,tf=tf,id=i,side=d)
    for tag,start,end in zip(['fit','val','nov','dec'],cuts,cuts[1:]):
     free=start;vals=[];pending=0
     for j in ids[(ids>=start)&(ids<end)]:
      if j<free:continue
      if en[j]<0 or en[j]>end:pending=1;break
      vals.append(net[j]*400);free=en[j]
     rec[tag+'_n']=len(vals);rec[tag+'_w']=sum(a>0 for a in vals);rec[tag+'_pnl']=sum(vals);rec[tag+'_open']=pending
    records.append(rec)
    if rec['fit_n']>=30 and rec['val_n']>=10 and rec['fit_pnl']>0 and rec['val_pnl']>0:
     score=min(rec['fit_pnl']/(rec['fit_n']+30),rec['val_pnl']/(rec['val_n']+30))
     for j in ids[ids>=cuts[2]]:
      events.append(dict(coin=coin,tf=tf,strategy=str(i),mix='video',side=d,t=x.index[j],entry=o[j],stop=sl[j],target=tp[j],quality=score))
 print(coin,len(events),flush=True)
 return records,events
def main():
 buildlib();coins=pd.read_csv('orbit/stopshadow_universe.csv').query('selected').coin.tolist()
 with ProcessPoolExecutor(6) as p:res=list(p.map(run,coins))
 x=pd.DataFrame([r for rows,_ in res for r in rows]);x.to_csv(P/'profiles.csv',index=False)
 v=pd.DataFrame([r for _,rows in res for r in rows]);v.to_csv(P/'events.csv',index=False)
if __name__=='__main__':main()

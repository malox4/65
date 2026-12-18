from .tempo_check import *
def slots(x):
 a=x[(x.rule=='ema')&(x.rv>=3)&(x.shock>=.02)&(x.wick>=.4)&~x.s.isin(['XAU','XAG'])].copy()
 a['m']=a.month;a['j']=a.i+2;a['left']=pd.to_datetime(a.t,unit='m').dt.days_in_month*1440-a.j
 a['mode']='impulse'
 for hours in (24,12,8,6,4):
  w=a.loc[~((a.t+300)//(60*hours)).duplicated()]
  w=w[w.d==1];ids=[];free=0
  for i,t in zip(w.index,w.t):
   if t>=free:ids.append(i);free=t+61
  z=w.loc[ids].reset_index(drop=True)
  for n in (15,30,60):
   b=evaluate(z,n)
   print(hours,n,np.round(score(b.usd),2),round(b.late.sum(),2),b.minutes.median(),np.round(score(b[b.m>8].usd),2)[:5])
   if hours in [12,24] and n==30:b.to_csv(ROOT/f'tempo_{hours}h.csv',index=False,float_format='%.9g')
if __name__=='__main__':slots(load(range(1,12)))

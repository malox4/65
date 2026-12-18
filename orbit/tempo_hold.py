from .tempo_dec import *
from .tempo_check import *
def build(s):
 try:
  x=pd.concat([pd.read_csv(folder/f'{s}_{d}.zip') for d in range(11,18)])
  t=x.open_time.values//60000
  assert np.array_equal(t,np.arange(1796947200//60,1797552000//60))
  a=x[['open','high','low','close','quote_volume','taker_buy_quote_volume']].values.T
  fees=json.load(open(f'decflow/{s}-fees.json'))
  f=np.zeros(len(t));times=[]
  for row in fees:
   i=row['fundingTime']//60000-t[0]
   if 0<=i<len(t):f[i]=float(row['fundingRate']);times.append(i)
  assert np.diff(np.r_[0,times,len(t)]).max()<=481
  np.save(f'guard/12_{s}.npy',np.vstack([a,f]))
  z=setups(a,np.load('guard/12_BTC.npy')[3])
  z=z[(z.rule=='ema')&(z.wick>=.4)&(z.shock>=.02)&(z.rv>=3)&(z.i+63<len(t))].copy()
  z['j']=z.i+2;z['left']=len(t)-z.j;z['m']=12;z['s']=s;z['mode']='impulse'
  z['t']=z.j+t[0];z['time']=pd.to_datetime(z.t+300,unit='m')
  return z
 except Exception as e:print('missing',s,repr(e));return None
if __name__=='__main__':
 build('BTC')
 with ThreadPoolExecutor(5) as pool:rows=list(pool.map(build,[s for s in pairs if s not in ['XAG','XAU','BTC']]))
 rows.append(build('BTC'))
 print('coverage',sum(y is not None for y in rows))
 x=pd.concat(rows,ignore_index=True).sort_values(['t','rv','s'],ascending=[True,False,True])
 print(x[['time','s','d','rv']].head(20))
 z=x.loc[~((x.t+300)//720).duplicated()]
 z=z[z.d==1];free=0;ids=[]
 for i,t in zip(z.index,z.t):
  if t>=free:ids.append(i);free=t+61
 if ids:
  b=evaluate(z.loc[ids].reset_index(drop=True))
  print(b.to_string(index=False))
  b.to_csv(ROOT/'tempo_december.csv',index=False)

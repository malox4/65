"""Independent paper screen for fully closed M1 candles, reset at UTC month start."""
import pandas as pd
from .rare_m1 import read,pairs
def scan(df,s):
 t=df.open_time//60000
 assert t.diff().dropna().eq(1).all()
 c=df.close;q=df.quote_volume
 r=c/c.shift(5)-1
 rv=q/q.shift(1).rolling(60).mean().clip(lower=1)
 flow=2*df.taker_buy_quote_volume/q.clip(lower=1)-1
 trend=c.ewm(span=20,adjust=False).mean()-c.ewm(span=50,adjust=False).mean()
 minute=(t+302)%1440
 base=(q>=100000)&(q.rolling(1440).sum()>=20000000)&minute.between(2,1380)&(t>=t.iloc[0]+1440)
 for d in (1,-1):
  body=d*(c-df.open)>0
  wick=(df[['open','close']].min(axis=1)-df.low if d==1 else df.high-df[['open','close']].max(axis=1))
  a=base&body&(r*d>=.02)&(rv>=3)&(trend*d>0)&(flow*d>.15)&(wick>=.4*(df.high-df.low))
  b=base&body&(r*d>=.012)&(rv>=10)&(flow*d<-.2)
  for label,mask,sl,tp in [('ema',a,.016,.012),('momentum',b,.02,.02)]:
   for i in df.index[mask]:
    yield dict(setup=label,s=s,d=d,t=int(t[i])+2,rv=rv[i],stop_factor=1-d*sl,target_factor=1+d*tp)
def first(rows):
 x=pd.DataFrame(rows)
 if x.empty:return x
 x['day']=(x.t+300)//1440
 x['time']=pd.to_datetime(x.t+300,unit='m')
 return x.sort_values(['t','rv','s'],ascending=[True,False,True]).drop_duplicates(['setup','day'])
def verify():
 from pathlib import Path
 rows=[]
 for path in Path('rare').glob('*_2.pkl'):
  m,s,_=path.stem.split('_')
  if int(m)<6:continue
  a=read(s,int(m),'1m')
  rows.extend(row for row in scan(a,s) if row['t']+61<a.open_time.iloc[-1]//60000+1)
 x=first(rows)
 ref=pd.read_csv(Path(__file__).with_name('rare_verified.csv'),parse_dates=['time'])
 ref['setup']=ref.key.str.split(':').str[0]
 match=x.merge(ref,on=['setup','s','d','time'],how='outer',indicator=True)
 print(match._merge.value_counts())
 assert match._merge.eq('both').all()
if __name__=='__main__':verify()

import pandas as pd,numpy as np
from pathlib import Path
root=Path(__file__).parent
x=pd.read_csv(root/'basket_trades.csv',parse_dates=['time'])
x['source']='btc'
x['usd']=x.wide_usd
y=pd.read_csv('top/mix_private.csv',parse_dates=['time'])
rows=[]
for mode in ['btc','btc+news','btc+reversal','btc+news+reversal']:
 a=pd.concat([x,y[y.source.isin(mode.split('+'))]]).sort_values(['time','source'])
 free=pd.Timestamp.min;keep=[]
 for i,t in enumerate(a.time):
  if t>=free:keep.append(i);free=t+pd.Timedelta(hours=1)
 g=a.iloc[keep]
 r=g.usd;days=r.groupby(g.time.dt.date).sum()
 eq=np.r_[0,r.cumsum()]
 samples=np.random.default_rng(65).choice(days.values,(10000,len(days))).sum(1)
 rows.append([mode,len(g),sum(r>0),100*(r>0).mean(),r.sum(),r.sum()-days.max(),r.sum()-1.2*len(g),max(np.maximum.accumulate(eq)-eq),r.min(),*np.percentile(samples,[2.5,97.5]),*[r[g.time.dt.month==m].sum() for m in range(8,13)]])
 print(mode,g.source.value_counts().to_dict())
df=pd.DataFrame(rows,columns='mode n wins win_pct net exday double_cost dd worst p025 p975 aug sep oct nov dec'.split())
print(df.round(2).to_string(index=False))
df.to_csv(root/'basket_blend.csv',index=False,float_format='%.6f')

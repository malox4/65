"""Offline signal generator. Inputs from news_mix and alert_replay. No orders."""
import pandas as pd,numpy as np,sys
from pathlib import Path
root=Path(__file__).parent
def generate(alerts):
 x=pd.read_csv('top/news_candidates.csv',parse_dates=['time'])
 news=x.query("source=='exchange' and mode=='follow' and votes>=2 and rr==1").sort_values(['time','volume','symbol'],ascending=[True,False,True]).drop_duplicates('time').copy()
 news['time']+=pd.Timedelta(minutes=5)
 news['source']='news'
 a=pd.read_csv(alerts,parse_dates=['entry']).query('rvotes>=1').copy()
 a['time']=a.entry+pd.Timedelta(minutes=1)
 a['usd']=a.fadeR2
 a['side']=-a.side
 a['source']='reversal'
 a['votes']=a.rvotes
 a['entry']=[np.load(f'top/perp_{s}.npz')['bars'][0,int((t-pd.Timestamp('2026-08-01 05:00')).total_seconds()/60)] for s,t in zip(a.symbol,a.time)]
 a['stop']=a.entry*(1-a.side*a.atr_pct)
 a['target']=a.entry*(1+2*a.side*a.atr_pct)
 fields='time source symbol side votes entry stop target usd'.split()
 allrows=pd.concat([news[fields],a[fields]]).sort_values(['time','source','votes','symbol'],ascending=[True,True,False,True])
 macro=pd.read_csv(root/'lab_news.csv',parse_dates=['utc']).utc+pd.Timedelta(hours=5)
 chosen=[];free=pd.Timestamp.min
 for r in allrows.itertuples(index=False):
  if r.time<free or r.time.hour==23:continue
  if ((macro-r.time).dt.total_seconds().abs()<=3600).any():continue
  chosen.append(r);free=r.time+pd.Timedelta(hours=1)
 return pd.DataFrame(chosen,columns=fields)
if __name__=='__main__':
 df=generate(sys.argv[1])
 df.to_csv('top/mix_private.csv',index=False)
 print(df.groupby('source').usd.agg(['size','sum']))

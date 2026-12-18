"""Match only public announcement identifiers and timestamps. No private feeds."""
import pandas as pd, re,json
from pathlib import Path
from urllib.request import urlopen
root=Path(__file__).parent
base=Path('announcements')
base.mkdir(exist_ok=True)
def run():
 x=pd.read_csv(root/'fast_trades.csv',parse_dates=['entry'])
 events={}
 for cat in (48,49,161):
  for i in range(1,101):
   path=base/f'bin{cat}_{i}'
   if not path.exists():
    url=f'https://www.binance.com/bapi/composite/v1/public/cms/article/list/query?type=1&catalogId={cat}&pageNo={i}&pageSize=50'
    path.write_bytes(urlopen(url,timeout=30).read())
   a=json.loads(path.read_bytes())['data']['catalogs'][0]['articles']
   for e in a:
    dt=pd.Timestamp(e['releaseDate'],unit='ms')+pd.Timedelta(hours=5)
    if pd.Timestamp('2026-08-06')<=dt<pd.Timestamp('2026-12-18'):
     events[e['code']]=(dt,cat,e['title'])
   if min(e['releaseDate'] for e in a)<pd.Timestamp('2026-08-05').value//10**6:break
 rows=[]
 for code,(dt,cat,title) in events.items():
  tokens=set(re.findall('[A-Z0-9]{2,}|币安人生',title))
  symbols=[s for s in sorted(x.symbol.unique()) if len(s)>=2 and (s in tokens or s+'USDT' in tokens)]
  rows.append((code,dt,cat,'+'.join(symbols)))
 e=pd.DataFrame(rows,columns=['code','local_time','catalog','tickers']).sort_values('local_time')
 e.to_csv(root/'fast_events.csv',index=False)
 print(e.groupby('catalog').size())
 for minutes in (60,360,1440):
  mask=[]
  for row in x.itertuples():
   age=(row.entry-e.local_time).dt.total_seconds()/60
   recent=e[(age>=1)&(age<=minutes)]
   mask.append((len(recent)>0,any(row.symbol in v.split('+') for v in recent.tickers)))
  for label,b in zip(('any','ticker'),zip(*mask)):
   f=x.loc[list(b)]
   print(minutes,label,len(f),f.atr1_4.sum()/10,f.atr1_be.sum()/10)
if __name__=='__main__':run()

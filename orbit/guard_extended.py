from .rare_m1 import ROOT,pd,np
import json
from urllib.request import urlopen
from pathlib import Path
def build():
 out={}
 for kind,dates in dict(Jobs='0306 0403 0508 0605 0702 0807 0904 1002 1106',CPI='0311 0410 0512 0610 0714 0812 0911 1014 1110',PPI='0318 0414 0513 0611 0715 0813 0910 1015 1113',FOMC='0318 0429 0617 0729 0916 1028').items():
  for d in dates.split():
   ts=pd.Timestamp('2026-'+d[:2]+'-'+d[2:]+(' 14:00' if kind=='FOMC' else ' 08:30'),tz='America/New_York')
   out[kind+d]=(kind,int(ts.timestamp()/60))
 Path('announcements').mkdir(exist_ok=True)
 for cat in [48,49,161]:
  for i in range(1,50):
   path=Path(f'announcements/bin{cat}_{i}')
   if not path.exists():
    url=f'https://www.binance.com/bapi/composite/v1/public/cms/article/list/query?type=1&catalogId={cat}&pageNo={i}&pageSize=50'
    try:path.write_bytes(urlopen(url,timeout=15).read())
    except Exception as e:print(cat,i,e);break
   a=json.loads(path.read_bytes())['data']['catalogs'][0]['articles']
   if not a:break
   for e in a:
    dt=pd.Timestamp(e['releaseDate'],unit='ms')
    if pd.Timestamp('2026-01-01')<=dt<pd.Timestamp('2026-12-01'):out[e['code']]=('bin'+str(cat),int(np.ceil(dt.timestamp()/60)))
   if min(e['releaseDate'] for e in a)<pd.Timestamp('2026-01-01').value//10**6:break
 x=pd.DataFrame.from_dict(out,orient='index',columns=['type','minute']).sort_values('minute')
 print(x.groupby('type').minute.agg(['min','size']))
 x.to_csv(ROOT/'guard_extended.csv',index_label='id')
if __name__=='__main__':build()

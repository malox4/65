from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import csv, urllib.parse,urllib.request as u,io,zipfile,time
def fetch(arg):
 s,m=arg;p=s+'USDT';name=f'{p}-15m-2026-{m:02}.zip'; file=Path('obdata')/name
 if file.exists():return
 url='https://data.binance.vision/data/spot/monthly/klines/'+urllib.parse.quote(p+'/15m/'+name)
 for _ in range(3):
  try:
   data=u.urlopen(url,timeout=60).read()
   with zipfile.ZipFile(io.BytesIO(data)) as z:raw=z.read(z.namelist()[0])
   file.write_bytes(data);return
  except Exception as e:err=str(e);time.sleep(2)
 print(name,err,flush=True)
if __name__=='__main__':
 Path('obdata').mkdir(exist_ok=True)
 with ThreadPoolExecutor(14) as pool:list(pool.map(fetch,[(r['symbol'],m) for m in [7,6] for r in csv.DictReader(open('orbit/universe100.csv'))]))

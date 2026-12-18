from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen
from pathlib import Path
import datetime as dt,zipfile,io
def get(item):
 s,d=item
 name=f'{s}USDT-metrics-{d}.zip'
 path=Path('oi')/name
 if path.exists():return
 for _ in range(2):
  try:
   data=urlopen(f'https://data.binance.vision/data/futures/um/daily/metrics/{s}USDT/'+name,timeout=35).read()
   with zipfile.ZipFile(io.BytesIO(data)) as z:z.read(z.namelist()[0])
   path.write_bytes(data);return
  except Exception as e:err=str(e)
 print(name,err,flush=True)
if __name__=='__main__':
 Path('oi').mkdir(exist_ok=True)
 with ThreadPoolExecutor(16) as p:list(p.map(get,[(s,dt.date(2026,11,30)-dt.timedelta(days=i)) for i in range(122) for s in ['BTC','ETH','SOL']]))

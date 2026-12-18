from .rare_m1 import *
from urllib.request import urlopen
from urllib.parse import quote
from concurrent.futures import ThreadPoolExecutor
import zipfile,io,json
folder=Path('tempodec');folder.mkdir(exist_ok=True)
def fetch(job):
 s,day=job;p=pairs[s]
 path=folder/f'{s}_{day}.zip'
 if path.exists():return
 url='https://data.binance.vision/data/futures/um/daily/klines/'+quote(f'{p}/1m/{p}-1m-2026-12-{day}.zip')
 for _ in range(2):
  try:
   raw=urlopen(url,timeout=16).read()
   assert zipfile.ZipFile(io.BytesIO(raw)).testzip() is None
   path.write_bytes(raw);return
  except Exception as e:err=e
 print('missing',s,day,err,flush=True)
if __name__=='__main__':
 with ThreadPoolExecutor(14) as pool:list(pool.map(fetch,[(s,d) for d in range(17,10,-1) for s in pairs if s not in ['XAU','XAG']]))

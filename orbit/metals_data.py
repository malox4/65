from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen
from pathlib import Path
import zipfile,io
base=Path('metals')
base.mkdir(exist_ok=True)
def fetch(item):
 s,m,k=item
 f=f'{s}USDT-{k}-2026-{m:02d}.zip'
 path=base/f
 if path.exists():return
 part='klines/'+s+'USDT/1m/' if k=='1m' else 'fundingRate/'+s+'USDT/'
 for _ in range(2):
  try:
   data=urlopen('https://data.binance.vision/data/futures/um/monthly/'+part+f,timeout=40).read()
   with zipfile.ZipFile(io.BytesIO(data)) as z:assert z.testzip() is None
   path.write_bytes(data);return
  except Exception as ex:err=str(ex)
 print(f,err)
if __name__=='__main__':
 with ThreadPoolExecutor(12) as pool:list(pool.map(fetch,[(s,m,k) for s in ['XAU','XAG'] for m in range(8,12) for k in ['1m','fundingRate']]))

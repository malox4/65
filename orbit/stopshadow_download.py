"""Public historical daily 1m data for the follow-up after the November entry cohort."""
import io,zipfile
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen
from concurrent.futures import ThreadPoolExecutor,as_completed
import pandas as pd
def get(c,d):
  p=Path('minute_daily')/f'{c}USDT-1m-{d}.zip'
  if p.exists():return c,d,'EXISTS'
  try:
    u='https://data.binance.vision/data/futures/um/daily/klines/'+quote(f'{c}USDT/1m/{p.name}')
    with urlopen(u,timeout=30) as f:b=f.read()
    with zipfile.ZipFile(io.BytesIO(b)) as z:
      if z.testzip() is not None:raise ValueError('CRC')
    tmp=p.with_suffix('.tmp');tmp.write_bytes(b);tmp.replace(p);return c,d,'OK'
  except Exception as e:return c,d,str(e)
if __name__=='__main__':
  Path('minute_daily').mkdir(exist_ok=True)
  x=pd.read_csv('orbit/stopshadow_universe.csv')
  with ThreadPoolExecutor(20) as p:
    for f in as_completed([p.submit(get,c,f'2026-12-{i:02d}') for c in x.loc[x.selected,'coin'] for i in range(1,19)]):print(*f.result(),flush=True)

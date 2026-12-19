from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen
from urllib.parse import quote
from pathlib import Path
import zipfile,io
root=Path(__file__).parent
pairs=[l.split(',')[0] for l in (root/'universe100.csv').read_text().splitlines()[1:]]
def fetch(item):
 s,m=item;p=s+'USDT';name=f'{p}-1h-2026-{m:02d}.zip'
 path=Path('bars')/name
 if path.exists():return
 try:
  raw=urlopen('https://data.binance.vision/data/spot/monthly/klines/'+quote(p+'/1h/'+name),timeout=15).read()
  assert zipfile.ZipFile(io.BytesIO(raw)).testzip() is None
  path.write_bytes(raw)
 except Exception as e:print(name,e,flush=True)
if __name__=='__main__':
 Path('bars').mkdir(exist_ok=True)
 with ThreadPoolExecutor(12) as pool:list(pool.map(fetch,[(s,m) for m in [11,10,9,8] for s in pairs]))

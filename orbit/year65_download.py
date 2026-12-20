"""Fetch public monthly futures candle archives, no credentials, no trading.
Existing archive only: December 2026 partial hourly JSONs are not changed."""
import argparse,io,zipfile
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen
from concurrent.futures import ThreadPoolExecutor
def get(root,coin,month):
    name=f'{coin}USDT-1h-{month}.zip';p=root/name
    if p.exists():return coin,month,'EXISTS'
    try:
        url='https://data.binance.vision/data/futures/um/monthly/klines/'+quote(f'{coin}USDT/1h/{name}')
        with urlopen(url,timeout=20) as r:data=r.read()
        if zipfile.ZipFile(io.BytesIO(data)).testzip() is not None:raise ValueError('Bad CRC')
        tmp=p.with_suffix('.tmp');tmp.write_bytes(data);tmp.replace(p)
        return coin,month,'OK'
    except Exception as e:return coin,month,str(e)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--archive',default='perp');x=a.parse_args();p=Path(x.archive)
    coins=sorted(f.stem for f in p.glob('*.json'))
    months=['2025-12']+[f'2026-{m:02d}' for m in range(1,12)]
    with ThreadPoolExecutor(16) as pool:
        for r in pool.map(lambda z:get(p,*z),[(c,m) for c in coins for m in months]): print(*r,sep=',',flush=True)

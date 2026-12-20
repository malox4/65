"""Public minute archives; never create minute prices from hourly data."""
import argparse, io, zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import quote
def get(coin, month, root):
    name=f'{coin}USDT-1m-{month}.zip'; p=root/name
    if p.exists(): return coin,month,'EXISTS'
    try:
        u='https://data.binance.vision/data/futures/um/monthly/klines/'+quote(f'{coin}USDT/1m/{name}')
        with urlopen(u,timeout=40) as f: data=f.read()
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if z.testzip() is not None:raise ValueError('CRC')
        tmp=p.with_suffix('.tmp');tmp.write_bytes(data);tmp.replace(p)
        return coin,month,'OK'
    except Exception as e:return coin,month,type(e).__name__+':'+str(e)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--months',nargs='+',default=['2025-12']+[f'2026-{m:02d}' for m in range(1,12)]);a.add_argument('--coins',nargs='+');a.add_argument('--workers',type=int,default=12);a.add_argument('--root',default='minute');args=a.parse_args()
    root=Path(args.root);root.mkdir(exist_ok=True)
    coins=args.coins or sorted(p.stem for p in Path('perp').glob('*.json'))
    priority=['BTC','ETH','ALGO','AR','DOT','JST','OP','THETA','SOL','XRP']
    coins=sorted(coins,key=lambda c:priority.index(c) if c in priority else len(priority))
    with ThreadPoolExecutor(args.workers) as p:
        for f in as_completed([p.submit(get,c,m,root) for c in coins for m in args.months]):print(*f.result(),flush=True)

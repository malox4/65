from .universe_futures import STORE,ROOT,ThreadPoolExecutor,quote,urlopen,io,zipfile,pd
def download(args):
    p,m,kind=args
    name=f'{p}-{kind}-2026-{m:02}.zip'
    path=STORE/name
    if path.exists():return
    folder=f'klines/{p}/1m/' if kind=='1m' else f'fundingRate/{p}/'
    for _ in range(3):
        try:
            raw=urlopen('https://data.binance.vision/data/futures/um/monthly/'+quote(folder+name),timeout=70).read()
            with zipfile.ZipFile(io.BytesIO(raw)) as z:z.read(z.namelist()[0])
            path.write_bytes(raw)
            return
        except Exception as e:
            error=str(e)
            if '404' in error:break
    print(name,error,flush=True)
if __name__=='__main__':
    STORE.mkdir(exist_ok=True,parents=True)
    pairs=pd.read_csv(ROOT/'lab_pairs.csv').pair.dropna()
    with ThreadPoolExecutor(16) as pool:
        list(pool.map(download,[(p,m,k) for m in [11,10,9,8] for k in ['1m','fundingRate'] for p in pairs]))

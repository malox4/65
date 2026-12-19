from .lab_data import download,pd,ROOT,ThreadPoolExecutor
if __name__=='__main__':
 from .lab_data import STORE
 STORE.mkdir(exist_ok=True,parents=True)
 pairs=list(pd.read_csv(ROOT/'lab_pairs.csv').pair.dropna())+['XAUUSDT','XAGUSDT']
 with ThreadPoolExecutor(10) as pool:
  list(pool.map(download,[(p,m,k) for m in (6,7) for p in pairs for k in ('1m','fundingRate')]))

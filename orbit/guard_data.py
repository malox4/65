from .rare_m1 import pairs
from .rare_data import download,ThreadPoolExecutor
if __name__=='__main__':
 with ThreadPoolExecutor(12) as pool:list(pool.map(download,[(p,m,k) for m in (4,3) for p in pairs.values() for k in ('1m','fundingRate')]))

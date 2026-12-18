from .guard_grid import *
from .rare_data import download,ThreadPoolExecutor
from .guard_bars import prep
def fetch():
 with ThreadPoolExecutor(18) as pool:list(pool.map(download,[(p,m,k) for m in (1,2) for p in pairs.values() for k in ('1m','fundingRate')]))
 with ProcessPoolExecutor(4) as ex:list(ex.map(prep,[(m,s) for m in (1,2) for s in pairs]))
 with ProcessPoolExecutor(4) as ex:list(ex.map(signal,[p for m in (1,2) for p in cache.glob(f'{m}_*.npy')]))
if __name__=='__main__':fetch()

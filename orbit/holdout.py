from sweep_data import *
if __name__=='__main__':
 names=[s for s in pairs if Path('perp',s+'USDT-1h-2026-08.zip').exists()]
 with ThreadPoolExecutor(14) as pool:list(pool.map(fetch,[(s,m) for m in [6,7] for s in names]))

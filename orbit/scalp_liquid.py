"""Sensitivity test. Run python -m orbit.scalp_liquid from project root."""
import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
import numpy as np
from . import scalp as s

def liquid(i):
    bars,events=s.prepare(i)
    coin=s.COINS.iloc[i].symbol
    v=np.concatenate([pd.read_csv(f'scalp/{coin}USDT-1m-2026-{m}.zip',header=None,usecols=[5]).values.ravel() for m in [10,11]])
    ok=s.roll(v,60,'min')>0
    return bars,events[ok[events[:,2].astype(int)-1]]

if __name__=='__main__':
    s.prices=[]; chunks=[]
    with ProcessPoolExecutor(6) as pool:
        for bars,events in pool.map(liquid,range(len(s.COINS))):
            s.prices.append(bars); chunks.append(events)
    s.frame=pd.DataFrame(np.vstack(chunks),columns='n k t priority coin side atr'.split()).astype({'t':int,'coin':int})
    with ProcessPoolExecutor(6,mp_context=mp.get_context('fork')) as pool:
        rows=sum(pool.map(s.evaluate,[(n,k) for n in [1,3,5] for k in range(len(s.NAMES))]),[])
    pd.DataFrame(rows).to_csv(s.ROOT/'scalp_liquid.csv',index=False,float_format='%.5f')

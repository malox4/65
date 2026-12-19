"""Offline USDT-M research. No account connection or order placement."""
from decimal import Decimal as D, ROUND_FLOOR
from pathlib import Path
import csv
ROOT=Path(__file__).parent
LEVERAGE=D(20)
def size(equity,risk_fraction,entry,stop,step,min_qty,min_notional,fee='0.0006',slip='0',funding='0'):
    """Long only. Supply actual exchange filters. None means skip."""
    eq,r,p,s,q,m,n,f,b,h=map(lambda x:D(str(x)),(equity,risk_fraction,entry,stop,step,min_qty,min_notional,fee,slip,funding))
    if not (eq>0 and 0<r<1 and p>s>0 and q>0 and min(m,n,f,b,h)>=0):raise ValueError('invalid input')
    per_unit=p-s+f*(p+s)+(b+h)*p
    qty=(eq*r/per_unit/q).to_integral_value(rounding=ROUND_FLOOR)*q
    if qty<=0 or qty<m or qty*p<n or qty*p*(1/LEVERAGE+f)>=eq:return None
    return dict(qty=qty,notional=qty*p,initial_margin=qty*p/LEVERAGE,planned_loss=qty*per_unit)
def test():
    v=size(1000,'.005',100,'98.4','.001','.001',5)
    assert v['planned_loss']<=5 and v['qty']==D('2.908')
    assert size(1,'.005',100,'98.4','.001','.001',5) is None
def replay():
    import numpy as np
    import pandas as pd
    data=pd.read_csv(ROOT/'tempo_12h.csv')
    assert len(data)==99 and data.time.is_monotonic_increasing
    results=[]
    for portion in [.01,.02,.05,.1]:
        for scenario,returns in [('base',data.usd),('delay',data.late),('double',data.usd-1.2),('delay_double',data.late-1.2)]:
            move=returns.to_numpy()/1000*20*portion
            curve=np.r_[1000,1000*np.cumprod(1+move)]
            dd=(1-curve/np.maximum.accumulate(curve)).max()*100
            results.append([portion*100,scenario,len(move),sum(move>0),curve[-1],dd,min(move)*100])
    with (ROOT/'risk20.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow('margin_pct scenario trades wins end_usdt max_closed_dd_pct worst_pct'.split())
        for row in results:w.writerow([*row[:4],*[round(float(x),4) for x in row[4:]]])
    ret=data.usd*.04
    print((ret>0).mean()*100,ret[ret>0].mean(),-ret[ret<0].mean(),results[4][5],ret.sum(),ret[ret>0].sum()/-ret[ret<0].sum())
if __name__=='__main__':test();replay()

"""Reprice the spot signal at the next open of a USDT perpetual, November only."""
import csv
import io
import zipfile
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote
from urllib.request import urlopen
import numpy as np
import pandas as pd
from .universe100 import ROOT,DIR,stamp,confluence

STORE=DIR/'futures'
def get(sym):
    pair=('1000' if sym in ('SHIB','PEPE','BONK','FLOKI','LUNC') else '')+sym+'USDT'
    for area,typ in [('klines','15m'),('fundingRate','fundingRate')]:
        name=f'{pair}-{typ}-2026-11.zip'
        file=STORE/name
        if file.exists():continue
        suffix='15m/' if typ=='15m' else ''
        url='https://data.binance.vision/data/futures/um/monthly/'+quote(area+'/'+pair+'/'+suffix+name)
        for _ in range(2):
            try:
                with urlopen(url,timeout=35) as res:raw=res.read()
                with zipfile.ZipFile(io.BytesIO(raw)) as z:z.read(z.namelist()[0])
                file.write_bytes(raw)
                break
            except Exception as exc:
                err=str(exc)
                if '404' in err:break
        else:
            print(sym,typ,err,flush=True)
        if not file.exists():
            return None
    return pair

if __name__=='__main__':
    STORE.mkdir(parents=True,exist_ok=True)
    coins=pd.read_csv(ROOT/'universe100.csv')
    with ThreadPoolExecutor(12) as pool:
        pairs=list(pool.map(get,coins.symbol))
    print('Missing',coins.symbol[pd.isna(pairs)].tolist(),flush=True)
    pd.DataFrame({'symbol':coins.symbol,'pair':pairs}).to_csv(STORE/'map.csv',index=False)


def reprice(symbol,pair):
    # Signal is fixed on closed spot bars. Map relative ATR to perpetual units.
    from .universe100 import load
    a=load(symbol)
    f=pd.read_csv(STORE/f'{pair}-15m-2026-11.zip')
    fee=pd.read_csv(STORE/f'{pair}-fundingRate-2026-11.zip')
    idx=np.searchsorted(a[:,0],stamp(11))
    times=f.open_time.to_numpy()//1000
    if not np.array_equal(times,a[idx:,0]) or fee.empty:
        raise ValueError('Incomplete market data')
    funding=fee.calc_time.to_numpy()/1000
    rates=fee.last_funding_rate.to_numpy()
    if not np.isfinite(rates).all() or np.diff(np.r_[stamp(11),funding,stamp(12)]).max()>8*3600+90:
        raise ValueError('Incomplete funding series')
    with np.load(DIR/f'{symbol}-rules.npz') as r:
        x=confluence(r['choch'],r['trend_pullback'])
        x=np.where(x==r['h4'],x,0)
        atr=r['A']
    trades=[]
    free=0
    o,h,l,c=[f[k].to_numpy() for k in ['open','high','low','close']]
    if not (np.isfinite(o+h+l+c).all() and np.all((h>=np.maximum(o,c))&(l<=np.minimum(o,c))&(l>0))):
        raise ValueError('OHLC')
    for i in np.flatnonzero(x[idx:]):
        if i<free or i+96>=len(f):continue
        d=int(x[idx+i])
        entry=o[i+1]
        risk=entry*max(.005,3*atr[idx+i]/a[idx+i+1,1])
        for j in range(i+1,i+97):
            if d*((l if d==1 else h)[j]-entry)<=-risk:
                gross=min(-1,d*(o[j]-entry)/risk)
                break
            if d*((h if d==1 else l)[j]-entry)>=3*risk:
                gross=3.
                break
            gross=d*(c[j]-entry)/risk
        free=j
        # Funding on positions open at the start of a funding interval.
        mask=(funding>times[i+1])&(funding<=times[j])
        carry=-d*entry/risk*rates[mask].sum()
        cost=.001*entry/risk
        trades.append([symbol,pair,times[i+1],times[j]+900,d,gross,carry,
                       gross+carry-cost,gross+carry-2*cost,a[idx+i-95:idx+i+1,6].sum()])
    return trades


def report():
    rows=[]
    missing=[]
    for sym,pair in pd.read_csv(STORE/'map.csv',keep_default_na=False).values:
        if not pair:
            missing.append(sym)
            continue
        try:
            rows.extend(reprice(sym,pair))
        except ValueError as e:
            print(sym,e)
            missing.append(sym)
    df=pd.DataFrame(rows,columns=['symbol','contract','enter','exit','side','gross','funding','R','stress','volume'])
    df=df.sort_values(['enter','volume','symbol'],ascending=[True,False,True]).reset_index(drop=True)
    active=[]
    df['cap5']=False
    for r in df.itertuples():
        active=[t for t in active if t>r.enter]
        if len(active)<5:
            active.append(r.exit)
            df.at[r.Index,'cap5']=True
    print('Skipped',missing)
    for sub in [df,df[df.cap5]]:
        print('active, trades, winners, net, funding, stress',sub.symbol.nunique(),len(sub),
              sum(sub.R>0),sub.R.sum(),sub.funding.sum(),sub.stress.sum())
        print(sub.groupby('side').R.agg(['size','sum']))
    for col in ['enter','exit']:
        df[col]=pd.to_datetime(df[col],unit='s',utc=True).dt.strftime('%Y-%m-%d %H:%M')
    df.drop(columns='volume').to_csv(ROOT/'universe_perps.csv',index=False,float_format='%.6f')

if __name__=='__main__':report()

"""Offline crypto setup replay. No broker, credentials, network, or orders.
Inspired by Jakeschincariol/day-trader-skill (MIT); independent implementation.
"""
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd

H = pd.Timedelta(hours=1)

def load_bars(root, coin):
    root = Path(root)
    parts = [pd.read_csv(f, header=None, skiprows=1) for f in sorted(root.glob(coin + 'USDT-1h-*.zip'))]
    f = root / (coin + '.json')
    if f.exists():
        parts.append(pd.DataFrame(json.loads(f.read_text())).iloc[:-1])
    if not parts:
        raise ValueError('No archive for '+coin)
    a = pd.concat(parts).astype(float)
    a.index = pd.to_datetime(a[0], unit='ms', utc=True)
    return a[~a.index.duplicated()].sort_index().asfreq('h')[[1,2,3,4]].rename(columns={1:'open',2:'high',3:'low',4:'close'})

def replay(bars, t, entry, stop, target, horizon=12, n=10000, seed=19, fee=.0016):
    """Bootstrap past three-hour sequences near the same UTC hour.
    Only completed historical candles; stop priority within ambiguous bars.
    """
    t = pd.Timestamp(t)
    if t.tzinfo is None or t != t.floor('h'):
        raise ValueError('Timezone-aware hourly entry time required')
    t=t.tz_convert('UTC')
    if min(entry, stop, target) <= 0 or (target-entry)*(stop-entry)>=0 or n<1 or horizon<1 or fee<0:
        raise ValueError('Invalid plan')
    direction = 1 if target > entry else -1
    hist = bars.loc[(bars.index >= t - pd.Timedelta(days=60)-H)&(bars.index < t)]
    rel = hist.div(hist.close.shift(), axis=0).iloc[1:]
    values = rel.to_numpy()
    valid = np.isfinite(values).all(axis=1)&(values>0).all(axis=1)
    if valid.sum()<24*20:
        raise ValueError('Fewer than 480 usable prior hours')
    rng = np.random.default_rng(seed)
    price = np.full(n,entry,dtype=float)
    exitprice = np.zeros(n)
    reason=np.full(n,'TIME',dtype='<U4')
    active=np.ones(n,dtype=bool)
    sizes=[]
    for offset in range(0,horizon,3):
        k=min(3,horizon-offset)
        hour=(t+offset*H).hour
        shift=(np.asarray(rel.index.hour)-hour+12)%24-12
        complete=np.r_[np.convolve(valid.astype(int),np.ones(k,dtype=int),'valid')==k, np.zeros(k-1,dtype=bool)]
        idx=np.flatnonzero((abs(shift)<=2)&complete)
        if len(idx)<60:
            raise ValueError('Insufficient time-matched blocks')
        sizes.append(len(idx))
        draw=rng.choice(idx,size=n)
        for j in range(k):
            o,h,l,c=(values[draw+j]*price[:,None]).T
            adverse=l if direction==1 else h
            favorable=h if direction==1 else l
            sl=active&((adverse-stop)*direction<=0)
            tp=active&~sl&((favorable-target)*direction>=0)
            exitprice[sl]=np.where((o[sl]-stop)*direction<=0,o[sl],stop)
            exitprice[tp]=target
            reason[sl]='SL'
            reason[tp]='TP'
            active&=~(sl|tp)
            price=c
    exitprice[active]=price[active]
    net=direction*(exitprice/entry-1)-fee
    risk=abs(entry-stop)/entry
    return dict(paths=n,seed=seed,history_hours=int(valid.sum()),min_blocks=min(sizes),
      tp=float(np.mean(reason=='TP')),sl=float(np.mean(reason=='SL')),timeout=float(np.mean(reason=='TIME')),
      positive=float(np.mean(net>0)),mean_net_pct=float(net.mean()*100),mean_R=float(net.mean()/risk),
      exit_p05=float(np.quantile(exitprice,.05)),exit_p50=float(np.quantile(exitprice,.5)),exit_p95=float(np.quantile(exitprice,.95)))

def evaluate(trades,root):
    """Historical replay of frozen input trade plans, chronological.
    Selection gate is illustrative and was chosen before this run.
    Past results are allowed only if the prior trade's exit bar has closed.
    """
    trades=trades.sort_values(['t','coin'])
    bars={}
    out=[]
    for r in trades.itertuples():
        prior=trades[(trades.end+H<=r.t)&(trades.t<r.t)]
        prior_mean=float(prior.net.mean()) if len(prior) else None
        try:
            if r.coin not in bars:bars[r.coin]=load_bars(root,r.coin)
            mc=replay(bars[r.coin],r.t,r.entry,r.stop,r.target)
            verdict='RESEARCH_PASS' if mc['mean_net_pct']>0 and len(prior)>=20 and prior_mean>0 else 'WAIT'
        except ValueError as exc:
            mc={'error':str(exc)}
            verdict='NO_DATA'
        out.append(dict(coin=r.coin,t=r.t,entry=r.entry,stop=r.stop,target=r.target,
            prior_n=len(prior),prior_mean=prior_mean,verdict=verdict,actual_net=r.net,group=r.group,**mc))
    return pd.DataFrame(out)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--bars',default='perp')
    p.add_argument('--plans',default='orbit/short24_far.csv')
    p.add_argument('--out',default='orbit/time_machine65_results.csv')
    a=p.parse_args()
    d=pd.read_csv(a.plans,parse_dates=['t','end'])
    x=evaluate(d,a.bars)
    x.to_csv(a.out,index=False)
    print(x.groupby(['group','verdict']).actual_net.agg(['size','mean','sum']).round(4))
    print(x.groupby('verdict').actual_net.agg(['size','mean','sum']).round(4))
if __name__=='__main__':main()

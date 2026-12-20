"""Independent test of pullback-in-trend idea demonstrated in Vembit reel.
No exchange calls. 5m quote high/low/close proxy (no open or volume).
Signals formed on closed bars, fill at NEXT close; no intrabar look-ahead.
"""
import argparse,json
from pathlib import Path
import numpy as np
import pandas as pd
from orbit.time_machine65 import load_bars

VARIANTS=('fixed','breakeven','confirm')
COSTS=(.0004,.0016,.0025)
def signals(b):
    c=b.close
    e9=c.ewm(span=9,adjust=False,min_periods=9).mean()
    e20=c.ewm(span=20,adjust=False,min_periods=20).mean()
    e50=c.ewm(span=50,adjust=False,min_periods=50).mean()
    tr=pd.concat([b.high-b.low,(b.high-c.shift()).abs(),(b.low-c.shift()).abs()],axis=1).max(axis=1,skipna=False)
    atr=tr.rolling(14,min_periods=14).mean()
    # Long/short mirrors; cross back above/below fast EMA after an actual pullback.
    l=(e20>e50)&(e20>e20.shift(3))&(c.shift()<=e9.shift())&(c>e9)&(atr/c>=.0008)
    s=(e20<e50)&(e20<e20.shift(3))&(c.shift()>=e9.shift())&(c<e9)&(atr/c>=.0008)
    # Slower trend proxy computed from trailing 3-bar aggregates of CLOSED bars.
    # Resampling is aligned by time, no future candles.
    step=b.index[1]-b.index[0]
    cc=c.resample(step*3,label='right',closed='left').last()
    counts=c.resample(step*3,label='right',closed='left').count()
    cc=cc.where(counts==3)
    slow=cc.ewm(span=8,adjust=False,min_periods=8).mean()-cc.ewm(span=21,adjust=False,min_periods=21).mean()
    aligned=slow.reindex(b.index+step,method='ffill');aligned.index=b.index
    return pd.DataFrame(dict(dir=l.astype(int)-s.astype(int),atr=atr,confirm=np.sign(aligned)),index=b.index)

def simulate(b,variant,fee):
    if len(b)<60:return []
    f=signals(b);out=[];i=50;step=b.index[1]-b.index[0]
    while i<len(b)-2:
        direction=int(f.dir.iloc[i])
        if not direction or (variant=='confirm' and f.confirm.iloc[i]!=direction):
            i+=1;continue
        j=i+1
        if b.index[j]-b.index[i]!=step or not np.isfinite(b.iloc[j]).all():
            i+=1;continue
        entry=float(b.close.iloc[j]);risk=float(f.atr.iloc[i])*1.2
        if not np.isfinite(risk) or risk<=0 or risk/entry>0.03:
            i+=1;continue
        stop=entry-direction*risk;target=entry+direction*2*risk
        if min(stop,target)<=0:i+=1;continue
        reason='OPEN';fill=entry;k=j;mae=0.;mfe=0.;moves=0
        while k+1<len(b):
            k+=1
            if b.index[k]-b.index[k-1]!=step or not np.isfinite(b.iloc[k]).all():
                k-=1;break
            hi,lo,close=(float(b[x].iloc[k]) for x in ('high','low','close'))
            adverse=lo if direction==1 else hi;fav=hi if direction==1 else lo
            mae=min(mae,direction*(adverse-entry)/entry*100)
            mfe=max(mfe,direction*(fav-entry)/entry*100)
            if direction*(adverse-stop)<=0:
                # No opening quote available in 5m source: modeled stop fill, not actual.
                reason='SL';fill=stop;break
            if direction*(fav-target)>=0:reason='TP';fill=target;break
            fill=close
            if variant=='breakeven' and direction*(close-entry)>=risk and direction*(entry-stop)>0:
                stop=entry;moves+=1
        gross=direction*(fill/entry-1)*100
        out.append(dict(entry_time=b.index[j].isoformat(),exit_time=b.index[k].isoformat(),
             direction=direction,entry=entry,exit_or_mark=fill,status=reason,gross_pct=gross,
             net_pct=gross-fee*100,mae_pct=mae,mfe_pct=mfe,bars_held=k-j,moves=moves))
        # Never count overlapping positions within the same symbol/config.
        i=max(k,j)+1
        if reason=='OPEN':break
    return out

def run(quote_dir,archive):
    rows=[]
    sources={}
    for p in Path(quote_dir).glob('*.json'):
        q=pd.DataFrame(json.loads(p.read_text()),columns=['timestamp','high','low','close'])
        q.index=pd.to_datetime(q.pop('timestamp'),unit='s',utc=True)
        q=q[~q.index.duplicated()].sort_index().asfreq('5min')
        if not q.isna().any().any() and len(q)>=60:sources[('5m',p.stem)]=q
    # Broader, deliberately separate H1 adaptation (not a 1m test).
    for p in sorted(Path(archive).glob('*.json')):
        coin=p.stem
        try:b=load_bars(archive,coin)[['high','low','close']]
        except (ValueError,KeyError):continue
        if len(b)<100:continue
        # Restrict to latest common period in previous archive; keep missing bars.
        b=b.loc['2026-08-01':'2026-12-15']
        if not len(b):continue
        sources[('1h',coin)]=b
    for (tf,coin),b in sources.items():
        for variant in VARIANTS:
            # Costs do not influence rules, so reuse simulated trade path.
            v=simulate(b,variant,0)
            for r in v:
                for fee in COSTS:
                    rows.append(dict(tf=tf,coin=coin,variant=variant,fee_pct=fee*100,**{**r,'net_pct':r['gross_pct']-fee*100}))
    return pd.DataFrame(rows)

def summarize(r):
    for keys,v in r.groupby(['tf','variant','fee_pct']):
        c=v[v.status!='OPEN']
        print(*keys,'coins',v.coin.nunique(),'closed',len(c),'open',len(v)-len(c),
            'win',round((c.net_pct>0).mean()*100,2),'mean',round(c.net_pct.mean(),4),
            'PF',round(c.loc[c.net_pct>0,'net_pct'].sum()/max(1e-12,-c.loc[c.net_pct<0,'net_pct'].sum()),3))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--quotes',default='/tmp/vembit65');a.add_argument('--archive',default='perp')
    a.add_argument('--out',default='orbit/pullback65_results.csv');x=a.parse_args()
    r=run(x.quotes,x.archive)
    summarize(r)
    # Compact aggregate artifact, per-trade data in local tmp for review.
    r.to_csv('/tmp/vembit65/trades.csv',index=False)
    def agg(v):
        c=v[v.status!='OPEN'];return pd.Series(dict(coins=v.coin.nunique(),closed=len(c),open=len(v)-len(c),
         win_pct=(c.net_pct>0).mean()*100,mean_net_pct=c.net_pct.mean(),profit_factor=c.loc[c.net_pct>0,'net_pct'].sum()/max(1e-12,-c.loc[c.net_pct<0,'net_pct'].sum())))
    r.groupby(['tf','variant','fee_pct']).apply(agg,include_groups=False).to_csv(x.out)

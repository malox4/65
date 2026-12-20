"""Research-only NY opening candle + Stochastic(5,3,3).

Input: closed OHLC candles with timezone-aware *opening* timestamps.
No exchange/API calls. The opening-candle rule is a reconstruction from a reel,
not a verified reproduction of its author's private backtest.
"""
import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path
import math
import numpy as np
import pandas as pd

STEP = pd.Timedelta(minutes=5)
NY = 'America/New_York'
COLS = ['open', 'high', 'low', 'close']

@dataclass(frozen=True)
class Candidate:
    signal_at: str
    direction: int
    stop: float
    reference: float
    k: float
    session: str

def validate(bars):
    if not isinstance(bars.index, pd.DatetimeIndex) or bars.index.tz is None:
        raise ValueError('Timezone-aware candle-open index required')
    if not bars.index.is_monotonic_increasing or bars.index.has_duplicates:
        raise ValueError('Sorted unique bars required')
    if not (bars.index.tz_convert('UTC') == bars.index.tz_convert('UTC').floor('5min')).all():
        raise ValueError('5-minute grid required')
    b = bars[COLS].astype(float)
    if not np.isfinite(b).all().all() or (b <= 0).any().any():
        raise ValueError('Missing or invalid OHLC')
    if ((b.high < b[['open','close','low']].max(axis=1)) |
        (b.low > b[['open','close','high']].min(axis=1))).any():
        raise ValueError('Invalid candle geometry')
    return b

def stochastic(b):
    lo = b.low.rolling(5).min()
    hi = b.high.rolling(5).max()
    raw = 100 * (b.close-lo)/(hi-lo).replace(0, np.nan)
    k = raw.rolling(3).mean()
    return k, k.rolling(3).mean()

def signals(bars):
    """One candidate max per NY weekday, with DST handled by IANA timezone.
    Equity holidays/early closes require caller-supplied exchange calendars.
    No retroactive signals after missing intraday data."""
    b = validate(bars)
    k, _ = stochastic(b)
    ny = b.index.tz_convert(NY)
    opening = (ny.hour==9)&(ny.minute==30)&(ny.weekday<5)
    out = []
    for i in np.flatnonzero(opening):
        if i < 7: continue
        local = ny[i]
        c = b.iloc[i]
        d = int(np.sign(c.close-c.open))
        if not d: continue
        limit = local.normalize()+pd.DateOffset(hours=16)
        # DateOffset is wall-clock safe on weekday sessions.
        for j in range(i,len(b)):
            if ny[j]>=limit or b.index[j]!=b.index[i]+(j-i)*STEP: break
            prev, now = k.iloc[j-1], k.iloc[j]
            if not np.isfinite([prev,now]).all(): continue
            if (d==1 and prev<=20<now) or (d==-1 and prev>=80>now):
                section=b.iloc[i:j+1]
                stop=float(section.low.min() if d==1 else section.high.max())
                ref=float(b.close.iloc[j])
                if d*(ref-stop)>0:
                    out.append(Candidate((b.index[j]+STEP).isoformat(),d,stop,ref,float(now),str(local.date())))
                break
    return out

def as_evidence(candidate, symbol, source_ref):
    """Bridge a closed 5m candidate to the evidence board, not a fill or order."""
    if not symbol or not source_ref: raise ValueError('Provenance required')
    return dict(family='session_stoch',id=f'{symbol}:{candidate.signal_at}',
                symbol=symbol,direction=candidate.direction,source_ref=source_ref,
                observed_at=candidate.signal_at,available_at=candidate.signal_at,
                candidate=asdict(candidate))

def replay(bars, rr=10., fee=.0016, slippage=.0002, session_exit=False):
    """Next-bar open fill; gap stops use adverse open; ambiguous bars stop first.
    No overlap per asset. Default leaves open positions unresolved, no time exit.
    Weekend/overnight gaps modeled only from observed opens, not hidden prices."""
    if not all(math.isfinite(x) for x in (rr,fee,slippage)) or rr<=0 or fee<0 or not 0<=slippage<.01:
        raise ValueError('Invalid replay settings')
    b=validate(bars); out=[]; busy_until=-1
    for s in signals(b):
        t=pd.Timestamp(s.signal_at)
        i=int(b.index.searchsorted(t))
        if i>=len(b) or b.index[i]!=t or i<=busy_until: continue
        if b.index[i].tz_convert(NY).date().isoformat()!=s.session or b.index[i].tz_convert(NY).hour>=16:continue
        d=s.direction
        entry=float(b.open.iloc[i])*(1+d*slippage)
        risk=d*(entry-s.stop)
        target=entry+d*rr*risk
        if risk<=0 or target<=0: continue
        end=None; reason='OPEN'; px=None
        for j in range(i,len(b)):
            row=b.iloc[j]
            # Missing intervals are not silently modeled as tradable.
            if j>i and b.index[j]-b.index[j-1]!=STEP:
                reason='DATA_GAP';break
            if d*(row.open-s.stop)<=0: px=float(row.open);reason='SL'
            elif d*(row.open-target)>=0: px=target;reason='TP'
            elif (row.low<=s.stop if d==1 else row.high>=s.stop): px=s.stop;reason='SL'
            elif (row.high>=target if d==1 else row.low<=target): px=target;reason='TP'
            elif session_exit and (b.index[j]+STEP).tz_convert(NY).hour>=16:
                px=float(row.close);reason='SESSION'
            if px is not None:
                end=(b.index[j]+STEP).isoformat();break
        busy_until=j if end else len(b)
        net=None if px is None else d*(px*(1-d*slippage)-entry)/entry-fee
        out.append(dict(**asdict(s),entry=entry,target=target,end=end,reason=reason,
                        net_pct=None if net is None else 100*net,
                        net_R=None if net is None else net/(risk/entry+fee+slippage)))
    return out

def summarize(rows):
    closed=[r for r in rows if r['net_R'] is not None]
    wins=[r['net_R'] for r in closed if r['net_R']>0]
    losses=[-r['net_R'] for r in closed if r['net_R']<0]
    return dict(signals=len(rows),closed=len(closed),unresolved=len(rows)-len(closed),
                win_pct=100*len(wins)/len(closed) if closed else None,
                mean_R=float(np.mean([r['net_R'] for r in closed])) if closed else None,
                profit_factor=sum(wins)/sum(losses) if losses else None)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('csv',help='CSV time,open,high,low,close; time must contain explicit timezone')
    p.add_argument('--session-exit',action='store_true')
    p.add_argument('--out',default='session_stoch65_results.json')
    a=p.parse_args()
    b=pd.read_csv(a.csv)
    b.index=pd.DatetimeIndex([pd.Timestamp(x) for x in b.pop('time')])
    if b.index.tz is None:raise ValueError('Timezone required')
    results={str(rr): {'summary':summarize(r),'trades':r} for rr in (2,3,5,10)
             for r in [replay(b,rr,session_exit=a.session_exit)]}
    Path(a.out).write_text(json.dumps(results,indent=2,allow_nan=False))
    print(json.dumps({k:v['summary'] for k,v in results.items()},indent=2))

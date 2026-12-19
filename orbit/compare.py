"""Closed M15 bars only. Python translations of default indicator rules in 65."""
import argparse
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from statistics import fmean
from time import time
from urllib.request import urlopen

from .engine import signal, NAMES

PRO, SWEEP, ST, EZ = 'Signal Mix PRO', 'Sweep', 'Supertrend TP', 'Liquidity EZ'
STEP = 900000
WARM = 2000


def load(symbol, end, pages, folder):
    if symbol not in ('BTC','ETH') or end > time()*1000 or end % (16*STEP):
        raise ValueError('Expected BTC/ETH and a closed UTC 4h boundary')
    bars = []
    for j in reversed(range(pages)):
        edge = end - j*1000*STEP
        file = folder / f'{symbol}-{edge}.json'
        if file.exists():
            raw = json.loads(file.read_text())
        else:
            url = ('https://api.binance.com/api/v3/klines?symbol=' + symbol +
                   'USDT&interval=15m&limit=1000&endTime=' + str(edge-1))
            with urlopen(url,timeout=45) as res:
                raw = json.load(res)
        if len(raw)!=1000:
            raise ValueError('Incomplete page')
        for i,r in enumerate(raw):
            t = r[0]
            o,h,l,c,v = map(float,r[1:6])
            if (t != edge-(1000-i)*STEP or r[6]!=t+STEP-1 or
                not (0 < l <= min(o,c) <= max(o,c) <= h and v >= 0 and math.isfinite(h+v))):
                raise ValueError(f'Invalid candle {t}')
            bars.append((t,o,h,l,c,v))
        if not file.exists():
            file.write_text(json.dumps(raw))
    return bars


def ema(old, x, n):
    return x if old is None else old + 2*(x-old)/(n+1)


def trend(bars, n):
    fast = slow = None
    direction = 0
    result = []
    for t,_,_,_,c,_ in bars:
        result.append(direction)
        if (t//STEP+1)%n == 0:
            fast, slow = ema(fast,c,20),ema(slow,c,50)
            direction = 1 if fast>slow else -1
    return result


def close_position(order, i, bar):
    _,_,h,l,c,_ = bar
    d,entry,risk = order['side'],order['entry'],order['risk']
    if (l if d==1 else h)*d <= entry*d-risk:
        return -1
    if (h if d==1 else l)*d >= entry*d+order['rr']*risk:
        return order['rr']
    if i-order['i']>=order['limit']:
        return d*(c-entry)/risk
    return None


def replay(bars, btc):
    if len(bars)!=len(btc) or any(a[0]!=b[0] for a,b in zip(bars,btc)):
        raise ValueError('BTC timestamps do not match')
    htf, ref = trend(bars,16),trend(btc,4)
    prices, tr, pct, density, volumes = [],[],[],[],[]
    pivots = {1:[], -1:[]}
    broken, block, line = {},{},{}
    levels = []
    pending = None
    atr = avg = upper = lower = st = None
    active, closed, events = {},{},[]
    baseline = {}
    last_ez = -100
    for i,bar in enumerate(bars):
        t,o,h,l,c,v = bar
        prev = bars[i-1] if i else bar
        po,ph,pl,pc = prev[1:5]
        mid = (h+l)/2
        span = max(h-l,.01)
        prices.append(c)
        volumes.append(v)
        density.append(v/span)
        avg = ema(avg,c,50)
        tr.append(max(h-l,abs(h-pc),abs(l-pc)))
        if i<13:
            continue
        atr = fmean(tr) if atr is None else (13*atr+tr[-1])/14
        pct.append(100*atr/c)
        old_st = st
        top,bot = mid+2.5*atr,mid-2.5*atr
        was_down = st==upper
        upper = top if upper is None or pc>upper else min(top,upper)
        lower = bot if lower is None or pc<lower else max(bot,lower)
        st = (lower if c>upper else upper) if was_down else (upper if c<lower else lower)
        if i<20 or atr<=0:
            continue
        if i>=WARM:
            baseline[i] = [k for k in range(4) if signal(prices[-17:],k,16)]
        ez_busy = EZ in active
        for name,order in list(active.items()):
            r = close_position(order,i,bar)
            if r is not None:
                order.update(exit_i=i,gross=r)
                closed[name]=i
                del active[name]

        def enter(name,d,risk,rr,limit,cool,why):
            if risk<=0 or name in active or i-closed.get(name,-1000)<cool:
                return
            order = dict(name=name,i=i,side=d,entry=c,risk=risk,rr=rr,
                         limit=limit,why=why)
            active[name]=order
            events.append(order)

        if old_st is not None:
            if c>st and pc<=old_st:
                enter(ST,1,1.5*atr,1,10**9,0,'flip')
            if c<st and pc>=old_st:
                enter(ST,-1,1.5*atr,1,10**9,0,'flip')
        vol = fmean(volumes[-20:])
        hv = v>1.3*vol
        rank_ok = len(pct)>500 and sum(x<=pct[-1] for x in pct[-501:-1])>=300
        # Sign-normalize prices so both directions use the same inequalities.
        for d in (-1,1):
            col = 2 if d==1 else 3
            swing = bars[i-5][col]*d
            if (all(x[col]*d<=swing for x in bars[i-10:i-5]) and
                    all(x[col]*d<swing for x in bars[i-4:i+1])):
                pivots[d].append((i-5,swing))
                levels.append((-d,-swing))
                levels = levels[-20:]
                broken.pop(d,None)
        for d in (1,-1):
            C,O,M,P = c*d,o*d,mid*d,pc*d
            H,L = (h,l) if d==1 else (-l,-h)
            PH,PL = (ph,pl) if d==1 else (-pl,-ph)
            wick = (min(C,O)-L)/span
            lows = [x[3] if d==1 else -x[2] for x in bars[i-20:i]]
            if L<min(lows)<C and C>O and C>=M and v>vol:
                risk = max(C-L+.2*atr,.5*atr)
                if risk<=3*atr:
                    enter(SWEEP,d,risk,3,60,1,'sweep20')
            structures, stops = [],[]
            if L<min(lows[-8:])<C and C>M:
                structures.append('sweep8')
            pts = pivots[d]
            if pts:
                level = pts[-1][1]
                if P<=level<C:
                    broken.setdefault(d,i)
                if 0<i-broken.get(d,-1000)<=16 and L<=level<C:
                    structures.append('BOS')
            old_line = line.pop(d,None)
            if len(pts)>1 and pts[-2][1]>pts[-1][1]:
                (a,x),(b,y) = pts[-2:]
                line[d]=x+(y-x)*(i-a)/(b-a)
                if old_line is not None and P<=old_line and C>line[d] and hv:
                    structures.append('trendline')
            if structures:
                stops.append(L)
            if C-O>=1.2*atr and C>PH and P<po*d:
                block[d]=(i,PH,PL)
            if d in block:
                start,hi,lo = block[d]
                if 2<=i-start<=40 and L<=hi<C:
                    structures.append('OB')
                    stops.append(lo)
                if C<lo:
                    del block[d]
            flow = []
            if hv and wick>=.55 and C>O:
                flow.append('brake')
            if hv and wick>=.65 and abs(C-O)<=.9*span and C>M:
                flow.append('DR')
            if density[-1]>1.5*fmean(density[-20:]) and wick>=.30 and C>M:
                flow.append('density')
            if hv and C>O and C>po*d and O<=P<po*d:
                flow.append('engulf')
            if structures and flow and htf[i]==ref[i]==d and rank_ok:
                risk = C-min(stops)+.1*atr
                if .005<=risk/c<=.025:
                    enter(PRO,d,risk,2,32,12,'+'.join(structures+flow))

        if not ez_busy and i-last_ez>=10:
            for d,x in levels:
                low = l if d==1 else -h
                if (x-low>=.1*atr and c*d>x and span>=.2*atr and
                    (min(o*d,c*d)-low)>=.35*span and abs(c-o)<=.65*span):
                    pending=(i,d,x,mid*d)
            if pending:
                j,d,x,m = pending
                if i-j>2:
                    pending=None
                elif (c*d>max(o*d,avg*d,x) and (c*d>=m if i==j else c*d>m)):
                    enter(EZ,d,1.5*atr,3,10**9,0,'reclaim')
                    last_ez=i
                    pending=None
    return baseline,[e for e in events if e['i']>=WARM]


def stamp(t):
    return datetime.fromtimestamp(t/1000,timezone.utc).strftime('%Y-%m-%d %H:%M')


def summarize(bars, btc, bps):
    base,events = replay(bars,btc)
    signals = {k for k,v in base.items() if v}
    rows = []
    for name in [PRO,SWEEP,ST,EZ]:
        all_orders = [x for x in events if x['name']==name]
        longs = {x['i'] for x in all_orders if x['side']==1}
        shorts = {x['i'] for x in all_orders if x['side']==-1}
        done = [x for x in all_orders if 'gross' in x]
        net = [x['gross']-bps*.0001*x['entry']/x['risk'] for x in done]
        overlap = [y for x,y in zip(done,net) if x['i'] in longs & signals]
        peak = dd = total = 0
        for val in net:
            total += val
            peak = max(total,peak)
            dd = max(dd,peak-total)
        last = [x for x,y in zip(net,done) if y['i']>=len(bars)-(len(bars)-WARM)//3]
        rows.append(dict(name=name,long=len(longs),short=len(shorts),
            match=len(longs & signals),matched_net=round(sum(overlap),3),matched_n=len(overlap),conflict=len(shorts & signals),
            by_rule=[sum(k in base[j] for j in longs) for k in range(4)],
            completed=len(done),wins=sum(x>0 for x in net),
            gross=round(sum(x['gross'] for x in done),3),net=round(total,3),
            dd=round(dd,3),last_n=len(last),last_net=round(sum(last),3)))
    fixed = []
    for k,name in enumerate(NAMES):
        indices = [j for j,v in base.items() if k in v]
        nxt = 0
        pnl = []
        for j in indices:
            if j>=nxt and j+7<len(bars):
                pnl.append(10000*(bars[j+7][4]/bars[j+1][4]-1)-bps)
                nxt=j+7
        fixed.append(dict(name=name,signals=len(indices),n=len(pnl),
                          mean_bps=round(fmean(pnl),3) if pnl else None))
    return dict(start=stamp(bars[WARM][0]),end=stamp(bars[-1][0]),bars=len(base),
                sha256=hashlib.sha256(json.dumps(bars).encode()).hexdigest(),
                any_long=len(signals),rules=fixed,rows=rows,
                pro=[dict(time=stamp(bars[x['i']][0]),side=x['side'],why=x['why'],
                     entry=x['entry'],risk=x['risk'],orbit=base[x['i']],gross=x.get('gross'))
                     for x in events if x['name']==PRO])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--end',default='2026-12-18',help='Exclusive UTC date')
    parser.add_argument('--pages',type=int,default=20,choices=range(4,101,2))
    parser.add_argument('--bps',type=float,default=10)
    parser.add_argument('--cache',type=Path,default=Path.home()/'.orbit-bars')
    args = parser.parse_args()
    if not 0<=args.bps<=1000:
        parser.error('Invalid cost')
    end = int(datetime.fromisoformat(args.end).replace(tzinfo=timezone.utc).timestamp()*1000)
    args.cache.mkdir(parents=True,exist_ok=True)
    btc = load('BTC',end,args.pages,args.cache)
    report = {'bps':args.bps}
    for name in ['BTC','ETH']:
        bars = btc if name=='BTC' else load(name,end,args.pages,args.cache)
        report[name] = summarize(bars,btc,args.bps)
    print(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False))


if __name__=='__main__':
    main()

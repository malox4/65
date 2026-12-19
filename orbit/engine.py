"""Deterministic research and paper execution. No broker order interface."""
import math
import random
import statistics as stats
from datetime import datetime, timezone

DEFAULT = dict(prob=60, qty=1, fee=.5, slip=0, target=6, stop=3, risk=1,
               exposure=0, cap=50, drawdown=0, maxdd=10, allowed=True)
NAMES = ['Импульс', 'Возврат к среднему', 'Пробой', 'Волатильность']


def simulate():
    rng = random.Random(85)
    price = 2358
    rows = []
    for i in range(900):
        price += rng.gauss(.032 * math.sin(i / 23), .27)
        rows.append([i * 60, price, price + .12])
    shift = rows[-1][1] - 2358
    for r in rows:
        r[1:] = [round(p - shift, 2) for p in r[1:]]
    rows.insert(-5, [rows[-6][0] + 30, 2358, 2357])
    return rows


def guardian(rows):
    good, audit = [], []
    for row in rows:
        reason = 'PASS'
        try:
            t, bid, ask = map(float, row)
            if not all(math.isfinite(v) and 0 < v < 1e12 for v in (bid, ask)) or not 0 <= t < 1e11:
                reason = 'Формат'
            elif good and t <= good[-1][0]:
                reason = 'Порядок'
            elif bid > ask:
                reason = 'Bid > Ask'
            elif ask - bid > .01 * bid:
                reason = 'Спред > 1%'
            else:
                good.append((t, bid, ask))
        except (ValueError, TypeError, OverflowError):
            reason = 'Формат'
        audit.append(reason)
    intervals = [b[0]-a[0] for a,b in zip(good, good[1:])]
    step = stats.median(intervals) if intervals else 0
    gaps = sum(x > step * 1.5 for x in intervals)
    return good, audit, gaps


def evaluate(s, paused=False, valid=True):
    p = s['prob']/100
    q = s['qty']
    costs = s['fee'] + s['slip'] * q
    win, loss = s['target'] * q - costs, s['stop'] * q + costs
    ev = round(p * win - (1 - p) * loss, 8)
    checks = {'Котировки': valid, 'Риск позиции': loss <= 100*s['risk'],
              'Экспозиция': 2358*q/100 + s['exposure'] <= s['cap'],
              'Просадка': s['drawdown'] < s['maxdd'],
              'Разрешение DEMO': s['allowed'] and not paused,
              'Положительное ожидание': ev > 0}
    return dict(win=round(win, 6), loss=round(-loss, 6), ev=ev, checks=checks,
                verdict='BUY' if all(checks.values()) else 'WAIT')


def signal(x, k, n):
    window = x[-n-1:-1]
    delta = x[-1] - stats.mean(window)
    sd = stats.pstdev(window)
    return [delta > sd*.45, delta < -sd, x[-1] > max(window),
            x[-1] > x[-2] and x[-1]-x[-2] > sd][k]


def test_window(prices, k, n, cost):
    equity = [0]
    wins = 0
    peak = dd = 0
    i = n
    while i+7 < len(prices):
        if signal(prices[i-n:i+1], k, n):
            pnl = prices[i+7]-prices[i+1]-cost
            wins += pnl > 0
            equity.append(round(equity[-1]+pnl, 6))
            peak = max(peak, equity[-1])
            dd = max(dd, peak-equity[-1])
            i += 7
        else:
            i += 1
    return dict(net=equity[-1], count=len(equity)-1, wins=wins, dd=dd, curve=equity)


def research(prices, cost, champion):
    a, b = len(prices)//2, len(prices)*3//4
    train, val, oos = prices[:a], prices[a:b], prices[b:]
    models = []
    for k in range(4):
        n = max((8,16,24), key=lambda m:test_window(train,k,m,cost)['net'])
        models.append([k,n,test_window(train,k,n,cost),test_window(val,k,n,cost)])
    k,n,t,v = max(models, key=lambda m:m[3]['net'])
    out = test_window(oos,k,n,cost)
    base = test_window(oos,*champion,cost)
    ok = all(m['count'] >= 5 and m['net'] > 0 for m in (t,v,out))
    return dict(candidate=[k,n], champion=champion, base=base, stages=[t,v,out],
                approved=ok and out['net']>base['net'], cost=cost,
                at=datetime.now(timezone.utc).isoformat(timespec='seconds'))


def paths(prices):
    rng = random.Random(123)
    changes = [b-a for a,b in zip(prices,prices[1:])]
    limit = stats.pstdev(changes)*math.sqrt(60)*.5
    groups = [0,0,0]
    traces = []
    for i in range(500):
        line = [prices[-1]]
        for change in rng.choices(changes,k=60):
            line.append(line[-1]+change)
        diff = line[-1]-line[0]
        groups[0 if diff>limit else 2 if diff < -limit else 1] += 1
        if i < 40:
            traces.append(line)
    return dict(groups=[n/5 for n in groups], traces=traces)
